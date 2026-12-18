/** @odoo-module **/

/**
 * Hospital invoices: the shared list page (DESIGN.md "List pages",
 * scss/list_board.scss) over the customer invoices issued for hospital
 * services (account.move with a hospital_billing_type), opened from four
 * menu entries (OPD/IPD/Lab/Pharmacy Invoices) pre-filtered by type - or a
 * kanban of the same invoices in one lane per status.
 *
 * The status tabs are the four buckets built on the native invoice
 * state/payment_state (Draft, Unpaid, Paid, Cancelled) and carry their
 * counts, since "how many are still unpaid" is the question this screen
 * exists to answer. Posting, payments and cancellation go through the
 * native invoice methods so the insurance split and payment registration
 * behave exactly as on the invoice form.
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
import {
    HOSPITAL_INVOICE_DOMAIN,
    HOSPITAL_BILLING_TYPE_LABEL,
    INVOICE_BUCKETS,
    INVOICE_BUCKET_DOMAIN,
    INVOICE_BUCKET_LABEL,
    INVOICE_BUCKET_BADGE,
    invoiceBucket,
    formatLocalDate,
    pagerRangeLabel,
} from "../hospital_dashboard/dashboard_common";
import { KANBAN_LIMIT, kanbanMoreLabel, storeViewMode, storedViewMode } from "../../js/board_kanban";

const ROLE_LABEL = { patient: _t("Patient Share"), insurer: _t("Insurer Share") };
const ROLE_BADGE = { patient: "hms-badge-blue", insurer: "hms-badge-violet" };

const BUCKET_TONE = { draft: "muted", unpaid: "amber", paid: "green", cancelled: "rose" };

const LIST_FIELDS = [
    "name", "invoice_date", "hospital_patient_id", "partner_id", "hospital_billing_type",
    "hospital_invoice_role", "hospital_insurance_company_id", "state", "payment_state",
    "amount_total", "amount_residual", "currency_id",
];

const DETAIL_FIELDS = [
    ...LIST_FIELDS,
    "hospital_insurance_coverage_pct", "hospital_insurance_policy_no",
    "hospital_split_move_id", "invoice_line_ids",
];

const ACTION_TYPE_XMLID = {
    opd: "medico_hospital_management.action_hospital_opd_billing",
    ipd: "medico_hospital_management.action_hospital_ipd_billing",
    lab: "medico_hospital_management.action_hospital_lab_billing",
    pharmacy: "medico_hospital_management.action_hospital_pharmacy_billing",
};

const INVOICE_ORDER = "invoice_date desc, id desc";
const PAGE_SIZE = 100;
const VIEW_KEY = "medico_hospital_management.billing_board.view";

export class BillingBoard extends Component {
    static template = "medico_hospital_management.BillingBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        // The menu offers four entry points (OPD/IPD/Lab/Pharmacy Invoices),
        // each its own ir.actions.client record carrying a different
        // context so this one component opens pre-filtered per entry point.
        const defaultType = (this.props.action && this.props.action.context && this.props.action.context.default_type) || "all";

        this.state = proxy({
            loading: true,
            searchQuery: "",
            typeFilter: defaultType,
            statusFilter: "all",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            invoices: [],
            columns: [],
            bucketCounts: {},
            outstanding: 0,
            // Company currency, as hospital_board_stats reports its amounts.
            statsCurrency: null,
            page: 1,
            total: 0,
            selected: null,
            selectedLoading: false,
            canCreate: false,
            confirmingId: null,
        });

        this.debouncedLoad = debounce(() => this.loadInvoices(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.loadInvoices()]);
        });
    }

    async loadAccess() {
        const isBilling = await user.hasGroup("medico_hospital_management.group_hospital_billing")
            .then(async (isB) => isB || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
            .catch(() => false);
        const canCreateMove = await user.checkAccessRight("account.move", "create").catch(() => false);
        this.state.canCreate = isBilling && canCreateMove;
    }

    // ── Headings and labels ───────────────────────────────────────────── //

    /** The card's title follows the entry point: "OPD Invoices", or just
     *  "Invoices" when every type is shown. */
    get boardTitle() {
        if (this.state.typeFilter === "all") {
            return _t("Invoices");
        }
        return _t("%s Invoices", this.typeLabel(this.state.typeFilter));
    }

    get totalLabel() {
        return this.countLabel(this.state.total);
    }

    countLabel(n) {
        return n === 1 ? _t("1 invoice") : _t("%(count)s invoices", { count: n });
    }

    /** What is still owed across everything the filters select - the number
     *  a billing desk actually chases. Posted, unreversed invoices only,
     *  as hospital_board_stats counts it. */
    get outstandingLabel() {
        const due = this.state.outstanding;
        return due ? _t("%s outstanding", this.formatMoney(due, this.state.statsCurrency)) : "";
    }

    get typeOptions() {
        return Object.entries(HOSPITAL_BILLING_TYPE_LABEL).map(([value, label]) => ({ value, label }));
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            ...INVOICE_BUCKETS.map((value) => ({ value, label: INVOICE_BUCKET_LABEL[value] })),
        ];
    }

    bucketCount(value) {
        if (value === "all") {
            return INVOICE_BUCKETS.reduce((n, b) => n + (this.state.bucketCounts[b] || 0), 0);
        }
        return this.state.bucketCounts[value] || 0;
    }

    typeLabel(t) {
        return HOSPITAL_BILLING_TYPE_LABEL[t] || t || "—";
    }

    roleLabel(role) {
        return ROLE_LABEL[role] || "";
    }

    roleBadgeClass(role) {
        return ROLE_BADGE[role] || "hms-badge-secondary";
    }

    bucketOf(inv) {
        return invoiceBucket(inv.state, inv.payment_state);
    }

    bucketLabel(inv) {
        return INVOICE_BUCKET_LABEL[this.bucketOf(inv)];
    }

    bucketBadgeClass(inv) {
        return INVOICE_BUCKET_BADGE[this.bucketOf(inv)] || "hms-badge-secondary";
    }

    /** Up to two initials for the patient avatar. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    /** The invoice is addressed to the patient, or to their insurer. */
    billedTo(inv) {
        const patient = inv.hospital_patient_id && inv.hospital_patient_id[1];
        return patient || (inv.partner_id && inv.partner_id[1]) || "";
    }

    /** What is still to be paid: the whole total until the invoice is
     *  confirmed, nothing once it is cancelled. */
    amountDue(inv) {
        if (inv.state === "draft") return inv.amount_total;
        if (inv.state === "cancel") return 0;
        return inv.amount_residual;
    }

    canRegisterPayment(inv) {
        return this.bucketOf(inv) === "unpaid";
    }

    canCancel(inv) {
        // button_cancel resets a posted invoice to draft first (a split one
        // together with its counterpart). Once a payment is reconciled the
        // board leaves it to the form: cancelling would unreconcile it.
        return inv.state === "draft" || (inv.state === "posted" && inv.payment_state === "not_paid");
    }

    formatMoney(amount, currency) {
        const currencyId = (currency && currency[0]) || user.activeCompany.currency_id;
        return formatCurrency(amount || 0, currencyId);
    }

    formatDate(raw) {
        if (!raw) return "—";
        const [y, m, d] = String(raw).split("-").map(Number);
        return formatLocalDate(new Date(y, m - 1, d), { day: "numeric", month: "short", year: "numeric" });
    }

    formatPct(pct) {
        return `${Number(pct || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    _baseDomain() {
        const domain = [...HOSPITAL_INVOICE_DOMAIN];
        if (this.state.typeFilter !== "all") {
            domain.push(["hospital_billing_type", "=", this.state.typeFilter]);
        }
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", ["hospital_patient_id", "ilike", q], ["name", "ilike", q], ["partner_id", "ilike", q]);
        }
        return domain;
    }

    async loadInvoices() {
        this.state.loading = true;
        try {
            const base = this._baseDomain();
            // The chips carry their counts, so the stats come back whichever
            // view is on screen.
            const statsPromise = this.orm.call("account.move", "hospital_board_stats", [],
                { domain: base.slice(HOSPITAL_INVOICE_DOMAIN.length) });

            if (this.isKanban) {
                const [, columns] = await Promise.all([statsPromise.then((s) => this._applyStats(s)), this._loadKanban(base)]);
                this.state.columns = columns;
                this.state.total = columns.reduce((sum, col) => sum + col.count, 0);
                return;
            }

            const domain = this.state.statusFilter === "all"
                ? base
                : [...base, ...INVOICE_BUCKET_DOMAIN[this.state.statusFilter]];
            const total = await this.orm.searchCount("account.move", domain);
            const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
            if (this.state.page > pageCount) this.state.page = pageCount;
            this.state.total = total;
            const [rows, stats] = await Promise.all([
                this.orm.searchRead("account.move", domain, LIST_FIELDS, {
                    order: INVOICE_ORDER,
                    limit: PAGE_SIZE,
                    offset: (this.state.page - 1) * PAGE_SIZE,
                }),
                statsPromise,
            ]);
            this.state.invoices = rows;
            this._applyStats(stats);
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load invoices."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    _applyStats(stats) {
        this.state.bucketCounts = Object.fromEntries(
            Object.entries(stats.buckets).map(([bucket, vals]) => [bucket, vals.count])
        );
        this.state.outstanding = stats.outstanding || 0;
        this.state.statsCurrency = stats.currency_id ? [stats.currency_id] : null;
        return stats;
    }

    _loadKanban(base) {
        return Promise.all(INVOICE_BUCKETS.map(async (bucket) => {
            const domain = [...base, ...INVOICE_BUCKET_DOMAIN[bucket]];
            const [count, rows] = await Promise.all([
                this.orm.searchCount("account.move", domain),
                this.orm.searchRead("account.move", domain, LIST_FIELDS, {
                    order: INVOICE_ORDER,
                    limit: KANBAN_LIMIT,
                }),
            ]);
            return {
                state: bucket,
                label: INVOICE_BUCKET_LABEL[bucket],
                tone: BUCKET_TONE[bucket],
                count,
                rows,
            };
        }));
    }

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        this.state.page = 1;
        storeViewMode(VIEW_KEY, mode);
        this.loadInvoices();
    }

    columnMoreLabel(col) {
        return kanbanMoreLabel(col);
    }

    async _reload(id) {
        await this.loadInvoices();
        if (this.state.selected && this.state.selected.id === id) {
            await this.selectInvoice(id);
        }
    }

    onSearchInput(ev) {
        this.state.page = 1;
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    onTypeChange(ev) {
        this.state.page = 1;
        this.state.typeFilter = ev.target.value;
        this.loadInvoices();
    }

    setStatusFilter(value) {
        this.state.page = 1;
        this.state.statusFilter = value;
        this.loadInvoices();
    }

    // ── Pager ─────────────────────────────────────────────────────────── //

    get pageCount() {
        return Math.max(1, Math.ceil(this.state.total / PAGE_SIZE));
    }

    get hasPager() {
        return !this.isKanban && this.state.total > PAGE_SIZE;
    }

    get pageStart() {
        return this.state.total ? (this.state.page - 1) * PAGE_SIZE + 1 : 0;
    }

    get pageEnd() {
        return Math.min(this.state.total, this.state.page * PAGE_SIZE);
    }

    get pagerRange() {
        return pagerRangeLabel(this.pageStart, this.pageEnd, this.state.total);
    }

    prevPage() {
        if (this.state.page > 1) {
            this.state.page -= 1;
            this.loadInvoices();
        }
    }

    nextPage() {
        if (this.state.page < this.pageCount) {
            this.state.page += 1;
            this.loadInvoices();
        }
    }

    // ── Invoice actions ───────────────────────────────────────────────── //

    async confirmInvoice(id) {
        if (this.state.confirmingId === id) return;
        this.state.confirmingId = id;
        try {
            const result = await this.orm.call("account.move", "action_post", [[id]]);
            // action_post may return a follow-up action (e.g. a wizard).
            if (result && typeof result === "object" && result.type) {
                await this.action.doAction(result, { onClose: () => this._reload(id) });
            }
            await this._reload(id);
        } catch (err) {
            await this._reload(id);
            const move = this.state.invoices.find((m) => m.id === id) ||
                (this.state.columns && this.state.columns.flatMap((c) => c.rows).find((m) => m.id === id));
            if (move && move.state === "posted") {
                this.notification.add(_t("This invoice has already been confirmed."), { type: "info" });
            } else {
                this.notification.add(err.message || _t("Could not confirm the invoice."), { type: "danger" });
            }
        } finally {
            this.state.confirmingId = null;
        }
    }

    async registerPayment(id) {
        try {
            const result = await this.orm.call("account.move", "action_register_payment", [[id]]);
            await this.action.doAction(result, { onClose: () => this._reload(id) });
        } catch (err) {
            this.notification.add(err.message || _t("Could not register the payment."), { type: "danger" });
        }
    }

    async cancelInvoice(id) {
        try {
            await this.orm.call("account.move", "button_cancel", [[id]]);
            await this._reload(id);
        } catch (err) {
            this.notification.add(err.message || _t("Could not cancel the invoice."), { type: "danger" });
        }
    }

    // ── Drawer ────────────────────────────────────────────────────────── //

    async selectInvoice(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("account.move", [id], DETAIL_FIELDS);
            const lines = rec.invoice_line_ids.length
                ? await this.orm.searchRead(
                    "account.move.line",
                    [["id", "in", rec.invoice_line_ids], ["display_type", "=", "product"]],
                    ["name", "quantity", "price_unit", "price_subtotal"],
                    { order: "sequence, id" })
                : [];
            rec.lines = lines;
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load the invoice."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    _openMove(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: id,
            views: [[false, "form"]],
            context: { default_move_type: "out_invoice" },
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this._openMove(this.state.selected.id);
    }

    openSplitInvoice() {
        const split = this.state.selected && this.state.selected.hospital_split_move_id;
        if (split) {
            this._openMove(split[0]);
        }
    }

    openNewForm() {
        const billingType = this.state.typeFilter !== "all" ? this.state.typeFilter : "opd";
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("New Invoice"),
            res_model: "account.move",
            views: [[false, "form"]],
            context: {
                default_move_type: "out_invoice",
                default_hospital_billing_type: billingType,
            },
            target: "current",
        });
    }

    openAdvancedView() {
        this.action.doAction(ACTION_TYPE_XMLID[this.state.typeFilter] || ACTION_TYPE_XMLID.opd);
    }
}

registry.category("actions").add("medico_hospital_management.BillingBoard", BillingBoard);
