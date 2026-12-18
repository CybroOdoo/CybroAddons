/** @odoo-module **/

/**
 * Prescriptions: the shared list page (DESIGN.md "List pages",
 * scss/list_board.scss) - one card holding the prescriptions, a row per one
 * with its medicines and next step - or a kanban of the same prescriptions
 * in one lane per status. Both open the detail drawer, which lists the
 * medicines read-only.
 *
 * Same scope boundary as every other board here: the draft/confirm/dispense
 * transitions call the model's own action_* methods, while adding or editing
 * medicine lines still needs the native form's editable one2many.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { todayStr, formatLocalDate, pagerRangeLabel } from "../hospital_dashboard/dashboard_common";
import { KANBAN_LIMIT, kanbanMoreLabel, storeViewMode, storedViewMode } from "../../js/board_kanban";

const STATE_LABEL = {
    draft: _t("Draft"),
    confirmed: _t("Confirmed"),
    dispensed: _t("Dispensed"),
    cancelled: _t("Cancelled"),
};
const STATE_BADGE = {
    draft: "hms-badge-secondary",
    confirmed: "hms-badge-blue",
    dispensed: "hms-badge-green",
    cancelled: "hms-badge-rose",
};
const STATE_TONE = { draft: "muted", confirmed: "blue", dispensed: "green", cancelled: "rose" };
const KANBAN_STATES = ["draft", "confirmed", "dispensed", "cancelled"];

const FREQUENCY_LABEL = {
    once: _t("Once Daily"),
    twice: _t("Twice Daily"),
    thrice: _t("Three Times Daily"),
    four: _t("Four Times Daily"),
    sos: _t("SOS (As Needed)"),
    other: _t("Other"),
};
const ROUTE_LABEL = {
    oral: _t("Oral"),
    iv: _t("Intravenous"),
    im: _t("Intramuscular"),
    sc: _t("Subcutaneous"),
    topical: _t("Topical"),
    inhaled: _t("Inhaled"),
};

const LIST_FIELDS = ["name", "patient_id", "doctor_id", "date", "state", "line_ids"];
const DETAIL_FIELDS = ["name", "patient_id", "doctor_id", "date", "state", "notes",
                       "opd_id", "ipd_id", "line_ids", "invoice_count"];
const LINE_FIELDS = ["medicine_name", "quantity", "dosage", "frequency", "route", "duration_days", "instructions"];

const PRESCRIPTION_ORDER = "date desc, id desc";
const PAGE_SIZE = 100;
const VIEW_KEY = "medico_hospital_management.prescription_board.view";

export class PrescriptionBoard extends Component {
    static template = "medico_hospital_management.PrescriptionBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    get totalLabel() {
        return this.countLabel(this.state.total);
    }

    countLabel(n) {
        return n === 1 ? _t("1 prescription") : _t("%s prescriptions", n);
    }

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            // Invoices are accounting documents: clinical staff see how many
            // there are (invoice_count) but cannot open them.
            canViewInvoices: false,
            canCreate: false,
            canConfirm: false,
            canDispense: false,
            canCancel: false,
            statusFilter: "all",
            searchQuery: "",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            prescriptions: [],
            columns: [],
            page: 1,
            total: 0,
            selected: null,
            selectedLoading: false,
        });

        this.debouncedLoad = debounce(() => this.loadPrescriptions(), 300);

        onWillStart(async () => {
            const [
                canReadMove,
                canCreate,
                isDoctor,
                isPharmacist,
                isManager,
                isBilling,
            ] = await Promise.all([
                user.checkAccessRight("account.move", "read").catch(() => false),
                user.checkAccessRight("hospital.prescription", "create").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_doctor").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_pharmacist").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_manager").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_billing").catch(() => false),
                this.loadPrescriptions(),
            ]);
            this.state.canViewInvoices = (isBilling || isManager) && canReadMove;
            this.state.canCreate = canCreate;
            this.state.canConfirm = isDoctor || isManager;
            this.state.canDispense = isPharmacist || isManager;
            this.state.canCancel = isDoctor || isPharmacist || isManager;
        });
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "draft", label: _t("Draft") },
            { value: "confirmed", label: _t("Confirmed") },
            { value: "dispensed", label: _t("Dispensed") },
            { value: "cancelled", label: _t("Cancelled") },
        ];
    }

    // ── Labels ────────────────────────────────────────────────────────── //

    stateLabel(s) {
        return STATE_LABEL[s] || s;
    }

    stateBadgeClass(s) {
        return STATE_BADGE[s] || "hms-badge-secondary";
    }

    frequencyLabel(f) {
        return FREQUENCY_LABEL[f] || f || "";
    }

    routeLabel(r) {
        return ROUTE_LABEL[r] || r || "";
    }

    /** Up to two initials for the patient avatar. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    formatDate(raw) {
        if (!raw) return "—";
        const [y, m, d] = String(raw).split("-").map(Number);
        const label = formatLocalDate(new Date(y, m - 1, d), { month: "short", day: "numeric", year: "numeric" });
        return raw === todayStr() ? _t("%s · Today", label) : label;
    }

    medicineCount(rec) {
        const n = rec.line_ids ? rec.line_ids.length : 0;
        return n === 1 ? _t("1 medicine") : _t("%s medicines", n);
    }

    isOpen(rec) {
        return rec.state === "draft" || rec.state === "confirmed";
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    /** Search only; the status tab applies to the list (the kanban's lanes
     *  are the statuses). */
    baseDomain() {
        const domain = [];
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", ["name", "ilike", q], ["patient_id", "ilike", q], ["doctor_id", "ilike", q]);
        }
        return domain;
    }

    async loadPrescriptions() {
        this.state.loading = true;
        try {
            if (this.isKanban) {
                await this.loadKanban();
                return;
            }
            const domain = this.baseDomain();
            if (this.state.statusFilter !== "all") {
                domain.push(["state", "=", this.state.statusFilter]);
            }
            const total = await this.orm.searchCount("hospital.prescription", domain);
            const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
            if (this.state.page > pageCount) this.state.page = pageCount;
            this.state.total = total;
            this.state.prescriptions = await this.orm.searchRead("hospital.prescription", domain, LIST_FIELDS, {
                order: PRESCRIPTION_ORDER,
                limit: PAGE_SIZE,
                offset: (this.state.page - 1) * PAGE_SIZE,
            });
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load prescriptions."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    async loadKanban() {
        const domain = this.baseDomain();
        const columns = await Promise.all(KANBAN_STATES.map(async (state) => {
            const stateDomain = [...domain, ["state", "=", state]];
            const [count, rows] = await Promise.all([
                this.orm.searchCount("hospital.prescription", stateDomain),
                this.orm.searchRead("hospital.prescription", stateDomain, LIST_FIELDS, {
                    order: PRESCRIPTION_ORDER,
                    limit: KANBAN_LIMIT,
                }),
            ]);
            return { state, label: STATE_LABEL[state], tone: STATE_TONE[state], count, rows };
        }));
        this.state.columns = columns;
        this.state.total = columns.reduce((sum, col) => sum + col.count, 0);
    }

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        this.state.page = 1;
        storeViewMode(VIEW_KEY, mode);
        this.loadPrescriptions();
    }

    columnMoreLabel(col) {
        return kanbanMoreLabel(col);
    }

    onSearchInput(ev) {
        this.state.page = 1;
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setStatusFilter(value) {
        this.state.page = 1;
        this.state.statusFilter = value;
        this.loadPrescriptions();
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
            this.loadPrescriptions();
        }
    }

    nextPage() {
        if (this.state.page < this.pageCount) {
            this.state.page += 1;
            this.loadPrescriptions();
        }
    }

    // ── Transitions and the drawer ────────────────────────────────────── //

    async runTransition(id, method) {
        try {
            await this.orm.call("hospital.prescription", method, [id]);
            await this.loadPrescriptions();
            if (this.state.selected && this.state.selected.id === id) {
                await this.selectPrescription(id);
            }
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async selectPrescription(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hospital.prescription", [id], DETAIL_FIELDS);
            rec.lines = rec.line_ids.length
                ? await this.orm.read("hospital.prescription.line", rec.line_ids, LINE_FIELDS)
                : [];
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load prescription."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    // ── Navigation ────────────────────────────────────────────────────── //

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.prescription",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.prescription",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedView() {
        this.action.doAction("medico_hospital_management.action_hospital_prescription");
    }

    async viewLinked(actionMethod) {
        if (!this.state.selected) return;
        if (actionMethod === "action_view_invoices" && !this.state.canViewInvoices) {
            return;
        }
        try {
            const result = await this.orm.call("hospital.prescription", actionMethod, [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.PrescriptionBoard", PrescriptionBoard);
