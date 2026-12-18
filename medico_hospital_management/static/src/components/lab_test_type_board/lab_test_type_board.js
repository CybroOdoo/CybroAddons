/** @odoo-module **/

/**
 * Lab test catalogue client action - browse the configured test types by
 * category with prices and reference ranges at a glance. Creating/editing
 * a test still routes to the native form; "Advanced View" is the standard
 * list/form action.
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

// Mirrors hospital.lab.test.type's `category` selection.
const CATEGORY_LABEL = {
    hematology: _t("Hematology"),
    biochemistry: _t("Biochemistry"),
    microbiology: _t("Microbiology"),
    serology: _t("Serology"),
    urine: _t("Urine Analysis"),
    imaging: _t("Imaging"),
    other: _t("Other"),
};

// Per-category icon + color variant (color classes defined in the scss).
const CATEGORY_STYLE = {
    hematology: { icon: "water_drop", color: "rose" },
    biochemistry: { icon: "science", color: "teal" },
    microbiology: { icon: "bug_report", color: "green" },
    serology: { icon: "colorize", color: "violet" },
    urine: { icon: "filter_alt", color: "amber" },
    imaging: { icon: "image", color: "blue" },
    other: { icon: "more_horiz", color: "muted" },
};

export class LabTestTypeBoard extends Component {
    static template = "medico_hospital_management.LabTestTypeBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            categoryFilter: "all",
            showArchived: false,
            tests: [],
            selected: null,
            canWrite: false,
            canCreate: false,
        });

        this.debouncedLoad = debounce(() => this.load(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.load()]);
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadAccess() {
        const [canWrite, canCreate] = await Promise.all([
            user.checkAccessRight("hospital.lab.test.type", "write").catch(() => false),
            user.checkAccessRight("hospital.lab.test.type", "create").catch(() => false),
        ]);
        this.state.canWrite = canWrite;
        this.state.canCreate = canCreate;
    }

    async load() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.showArchived) {
                domain.push(["active", "=", false]);
            }
            if (this.state.categoryFilter !== "all") {
                domain.push(["category", "=", this.state.categoryFilter]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", ["name", "ilike", q], ["code", "ilike", q]);
            }
            this.state.tests = await this.orm.searchRead(
                "hospital.lab.test.type",
                domain,
                ["name", "code", "category", "price", "currency_id", "reference_range", "unit",
                 "normal_low", "normal_high", "notes", "active"],
                { order: "category asc, name asc", context: { active_test: !this.state.showArchived } }
            );
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load test types."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Derived / formatting ─────────────────────────────────────────── //

    get categoryOptions() {
        return [
            { value: "all", label: _t("All") },
            ...Object.entries(CATEGORY_LABEL).map(([value, label]) => ({ value, label })),
        ];
    }

    get categoryCount() {
        return new Set(this.state.tests.map((t) => t.category)).size;
    }

    categoryLabel(c) {
        return CATEGORY_LABEL[c] || c || "—";
    }

    categoryIcon(c) {
        return (CATEGORY_STYLE[c] || CATEGORY_STYLE.other).icon;
    }

    categoryColor(c) {
        return (CATEGORY_STYLE[c] || CATEGORY_STYLE.other).color;
    }

    price(rec) {
        if (!rec.price) {
            return "—";
        }
        return formatCurrency(rec.price, rec.currency_id && rec.currency_id[0]);
    }

    /** Human-readable normal range: explicit text wins, else low–high unit. */
    range(rec) {
        if (rec.reference_range) {
            return rec.reference_range;
        }
        if (rec.normal_low || rec.normal_high) {
            const unit = rec.unit ? ` ${rec.unit}` : "";
            return `${rec.normal_low ?? "—"} – ${rec.normal_high ?? "—"}${unit}`;
        }
        return "";
    }

    /** "low / high" with dashes for unset bounds (QWeb has no ?? operator). */
    lowHigh(rec) {
        const fmt = (v) => (v === undefined || v === null || v === false ? "—" : v);
        return `${fmt(rec.normal_low)} / ${fmt(rec.normal_high)}`;
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setCategoryFilter(value) {
        this.state.categoryFilter = value;
        this.load();
    }

    toggleArchived() {
        this.state.showArchived = !this.state.showArchived;
        this.load();
    }

    select(test) {
        this.state.selected = test;
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.lab.test.type",
            views: [[false, "form"]],
            target: "current",
            context: this.state.categoryFilter !== "all" ? { default_category: this.state.categoryFilter } : {},
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.lab.test.type",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedList() {
        this.action.doAction("medico_hospital_management.action_hospital_lab_test_type");
    }

    viewRequests() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Lab Requests · %s", this.state.selected.name),
            res_model: "hospital.lab.request",
            views: [[false, "list"], [false, "form"]],
            domain: [["test_type_ids", "in", [this.state.selected.id]]],
            target: "current",
        });
    }

    async toggleArchive() {
        const rec = this.state.selected;
        if (!rec) return;
        try {
            await this.orm.write("hospital.lab.test.type", [rec.id], { active: !rec.active });
            this.notification.add(rec.active ? _t("Test type archived.") : _t("Test type restored."), { type: "success" });
            this.state.selected = null;
            await this.load();
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.LabTestTypeBoard", LabTestTypeBoard);
