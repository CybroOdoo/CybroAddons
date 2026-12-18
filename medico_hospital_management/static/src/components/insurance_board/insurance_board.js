/** @odoo-module **/

/**
 * Insurance companies: the shared list page (DESIGN.md "List pages",
 * scss/list_board.scss) - the insurer directory for billing staff, as a
 * list or, through the switch, a card grid. Insurers have no workflow, so
 * there are no status lanes: the grid is the same cards in one cream area
 * (.hms-kb-grid), exactly as All Patients does it.
 *
 * Each row carries the coverage %, contact details and how much that insurer
 * has been billed for (its confirmed insurer-share invoices) and still owes.
 * Creating/editing still routes to the native form; "Advanced View" is the
 * standard list/form.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { formatCurrency } from "@web/core/currency";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { openHospitalInvoices } from "../hospital_dashboard/dashboard_common";
import { storeViewMode, storedViewMode } from "../../js/board_kanban";

const VIEW_KEY = "medico_hospital_management.insurance_board.view";

// Insurer-share invoices are only created (and posted) when an insured
// patient invoice is confirmed; cancelled ones no longer count.
const INSURER_INVOICE_DOMAIN = [
    ["move_type", "=", "out_invoice"],
    ["hospital_invoice_role", "=", "insurer"],
    ["state", "=", "posted"],
];

export class InsuranceBoard extends Component {
    static template = "medico_hospital_management.InsuranceBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            showArchived: false,
            // "list" | "kanban" (the card grid), remembered per browser.
            viewMode: storedViewMode(VIEW_KEY),
            companies: [],
            // insurer id -> { count, billed, due } of its insurer-share invoices
            billingStats: {},
            selected: null,
            canWrite: false,
            canCreate: false,
        });

        this.debouncedLoad = debounce(() => this.load(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.loadBillingStats(), this.load()]);
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadAccess() {
        const [canWrite, canCreate] = await Promise.all([
            user.checkAccessRight("hospital.insurance.company", "write").catch(() => false),
            user.checkAccessRight("hospital.insurance.company", "create").catch(() => false),
        ]);
        this.state.canWrite = canWrite;
        this.state.canCreate = canCreate;
    }

    async loadBillingStats() {
        // A role without invoice read access just sees no stats.
        try {
            const groups = await this.orm.formattedReadGroup(
                "account.move",
                [...INSURER_INVOICE_DOMAIN, ["hospital_insurance_company_id", "!=", false]],
                ["hospital_insurance_company_id"],
                ["__count", "amount_total_signed:sum", "amount_residual_signed:sum"]
            );
            const stats = {};
            for (const g of groups) {
                const id = g.hospital_insurance_company_id && g.hospital_insurance_company_id[0];
                if (id) {
                    stats[id] = {
                        count: g["__count"] || 0,
                        billed: g["amount_total_signed:sum"] || 0,
                        due: g["amount_residual_signed:sum"] || 0,
                    };
                }
            }
            this.state.billingStats = stats;
        } catch {
            this.state.billingStats = {};
        }
    }

    async load() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.showArchived) {
                domain.push(["active", "=", false]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", "|", "|",
                    ["name", "ilike", q], ["code", "ilike", q],
                    ["phone", "ilike", q], ["email", "ilike", q]);
            }
            this.state.companies = await this.orm.searchRead(
                "hospital.insurance.company",
                domain,
                ["name", "code", "phone", "email", "website", "coverage_percentage", "partner_id", "notes", "active"],
                { order: "name asc", context: { active_test: !this.state.showArchived } }
            );
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load insurance companies."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Derived / formatting ─────────────────────────────────────────── //

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        storeViewMode(VIEW_KEY, mode);
    }

    statsFor(id) {
        return this.state.billingStats[id] || { count: 0, billed: 0, due: 0 };
    }

    get subtitle() {
        const insurers = this.state.companies.length;
        const invoices = this.state.companies.reduce((n, c) => n + this.statsFor(c.id).count, 0);
        return _t("%(insurers)s insurers · %(invoices)s insurer invoices", { insurers, invoices });
    }

    initials(name) {
        return (name || "")
            .split(/\s+/)
            .filter(Boolean)
            .slice(0, 2)
            .map((w) => w[0].toUpperCase())
            .join("");
    }

    coverage(rec) {
        const pct = rec.coverage_percentage || 0;
        return `${Number.isInteger(pct) ? pct : pct.toFixed(1)}%`;
    }

    invoicesTitle(id) {
        const stats = this.statsFor(id);
        return _t("%(count)s invoices · %(billed)s billed · %(due)s due", {
            count: stats.count, billed: this.money(stats.billed), due: this.money(stats.due),
        });
    }

    /** Bar width, clamped to 0-100 (percentages >100 are data errors, not layout). */
    coverageWidth(rec) {
        return Math.min(100, Math.max(0, rec.coverage_percentage || 0));
    }

    money(amount) {
        return formatCurrency(amount || 0, user.activeCompany.currency_id);
    }

    websiteHref(url) {
        if (!url) {
            return "#";
        }
        return /^https?:\/\//i.test(url) ? url : `https://${url}`;
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    toggleArchived() {
        this.state.showArchived = !this.state.showArchived;
        this.load();
    }

    select(company) {
        this.state.selected = company;
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.insurance.company",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.insurance.company",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedList() {
        this.action.doAction("medico_hospital_management.action_hospital_insurance_company");
    }

    openPartner() {
        const partner = this.state.selected && this.state.selected.partner_id;
        if (!partner) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: partner[0],
            views: [[false, "form"]],
            target: "current",
        });
    }

    async viewInvoices() {
        const insurer = this.state.selected;
        if (!insurer) return;
        try {
            await openHospitalInvoices(
                this.action,
                [...INSURER_INVOICE_DOMAIN, ["hospital_insurance_company_id", "=", insurer.id]],
                _t("Invoices · %(insurer)s", { insurer: insurer.name }),
            );
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async toggleArchive() {
        const rec = this.state.selected;
        if (!rec) return;
        try {
            await this.orm.write("hospital.insurance.company", [rec.id], { active: !rec.active });
            this.notification.add(rec.active ? _t("Insurance company archived.") : _t("Insurance company restored."), { type: "success" });
            this.state.selected = null;
            await this.load();
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.InsuranceBoard", InsuranceBoard);
