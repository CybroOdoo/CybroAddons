/** @odoo-module **/

/**
 * IPD Admissions: the shared list page (DESIGN.md "List pages",
 * scss/list_board.scss) - one card holding the admissions, a row per stay
 * with its ward/bed, length of stay and next step - or a kanban of the same
 * stays in one lane per status. Both open the detail drawer.
 *
 * Defaults to the patients currently admitted (the thing staff check most
 * often - "who's in the hospital right now"), with a ward filter beside the
 * status tabs since an IPD screen is read ward by ward.
 *
 * Same scope boundary as the other boards: admit/cancel are safe one-click
 * transitions calling the model's own action_* methods; discharge needs a
 * discharge summary first (enforced by the model itself), so the drawer
 * collects that inline rather than either blind-calling the action (which
 * would just error) or bouncing the user out to the native form. A full
 * edit of the clinical fields still routes to the native form.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime } from "@web/core/l10n/dates";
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
    admitted: _t("Admitted"),
    discharged: _t("Discharged"),
    cancelled: _t("Cancelled"),
};
const STATE_BADGE = {
    draft: "hms-badge-secondary",
    admitted: "hms-badge-amber",
    discharged: "hms-badge-green",
    cancelled: "hms-badge-rose",
};
const STATE_TONE = { draft: "muted", admitted: "amber", discharged: "green", cancelled: "rose" };
const KANBAN_STATES = ["draft", "admitted", "discharged", "cancelled"];

const DIET_LABEL = {
    normal: _t("Normal"),
    diabetic: _t("Diabetic"),
    low_salt: _t("Low Salt"),
    liquid: _t("Liquid"),
    npo: _t("NPO"),
};

const LIST_FIELDS = [
    "name", "patient_id", "doctor_id", "ward_id", "bed_id", "state",
    "admission_date", "discharge_date", "expected_discharge", "days_admitted",
    "diet_type", "diagnosis", "admission_reason",
];

const DETAIL_FIELDS = [
    "name", "patient_id", "doctor_id", "ward_id", "bed_id", "state",
    "admission_date", "discharge_date", "expected_discharge", "days_admitted",
    "admission_reason", "diagnosis", "secondary_diagnosis", "treatment_notes",
    "discharge_summary", "diet_type",
    "prescription_ids", "lab_request_ids", "invoice_count",
];

// The most recent admissions first; ties broken by the newest record.
const IPD_ORDER = "admission_date desc, id desc";

// Records per page; the pager only appears once a screen holds more than this.
const PAGE_SIZE = 100;

const VIEW_KEY = "medico_hospital_management.ipd_board.view";

export class IpdBoard extends Component {
    static template = "medico_hospital_management.IpdBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    get totalLabel() {
        return this.countLabel(this.state.total);
    }

    countLabel(n) {
        return n === 1 ? _t("1 admission") : _t("%s admissions", n);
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
            canDischarge: false,
            canAdmit: false,
            statusFilter: "admitted",
            wardFilter: "all",
            searchQuery: "",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            wards: [],
            admissions: [],
            // Kanban: { state, label, tone, rows, count } per status lane.
            columns: [],
            page: 1,
            total: 0,
            selected: null,
            selectedLoading: false,
            // Whether the selected stay's patient has a photo (else initials).
            selectedHasPhoto: false,
            dischargeDraft: "",
            dischargeError: false,
            discharging: false,
        });

        this.debouncedLoad = debounce(() => this.loadAdmissions(), 300);

        onWillStart(async () => {
            const [isBilling, canReadMove, canDischarge, canAdmit, wards] = await Promise.all([
                user.hasGroup("medico_hospital_management.group_hospital_billing")
                    .then(async (isB) => isB || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                user.checkAccessRight("account.move", "read").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_doctor")
                    .then(async (isDoc) => isDoc || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                user.checkAccessRight("hospital.ipd", "create").catch(() => false),
                this.orm.searchRead("hospital.ward", [], ["name"], { order: "name asc" }).catch(() => []),
                this.loadAdmissions(),
            ]);
            this.state.canViewInvoices = isBilling && canReadMove;
            this.state.canDischarge = canDischarge;
            this.state.canAdmit = canAdmit;
            this.state.wards = wards;
        });
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "draft", label: _t("Draft") },
            { value: "admitted", label: _t("Admitted") },
            { value: "discharged", label: _t("Discharged") },
            { value: "cancelled", label: _t("Cancelled") },
        ];
    }

    get wardHeading() {
        if (this.state.wardFilter === "all") {
            return _t("IPD Admissions");
        }
        const ward = this.state.wards.find((w) => w.id === this.state.wardFilter);
        return ward ? ward.name : _t("IPD Admissions");
    }

    // ── Labels ────────────────────────────────────────────────────────── //

    stateLabel(s) {
        return STATE_LABEL[s] || s;
    }

    stateBadgeClass(s) {
        return STATE_BADGE[s] || "hms-badge-secondary";
    }

    dietLabel(d) {
        return DIET_LABEL[d] || d || "";
    }

    /** Up to two initials for the patient avatar. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    patientAvatarUrl(rec) {
        return `/web/image/hospital.patient/${rec.patient_id[0]}/image_1920/112x112`;
    }

    bedLabel(rec) {
        return rec.bed_id ? rec.bed_id[1] : "—";
    }

    wardLabel(rec) {
        return rec.ward_id ? rec.ward_id[1] : "—";
    }

    /**
     * A short local date. Takes either a Datetime field (admission /
     * discharge, which the ORM hands over in UTC and which therefore has to
     * go through the user's timezone first) or a plain Date one
     * (expected discharge).
     */
    formatDate(raw) {
        if (!raw) return "—";
        let date;
        if (String(raw).includes(" ")) {
            date = deserializeDateTime(raw).toJSDate();
        } else {
            const [y, m, d] = String(raw).split("-").map(Number);
            date = new Date(y, m - 1, d);
        }
        return formatLocalDate(date, { month: "short", day: "numeric", year: "numeric" });
    }

    formatDateTime(raw) {
        if (!raw) return "—";
        const dt = deserializeDateTime(raw);
        return formatLocalDate(dt.toJSDate(), {
            month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit",
        });
    }

    /**
     * Length of stay: the day of the stay the patient is currently on
     * (the admission day is day 1, so this is days_admitted + 1), or the
     * total number of days once they have left.
     */
    stayValue(rec) {
        const days = rec.days_admitted || 0;
        if (rec.state === "admitted") {
            return _t("Day %s", days + 1);
        }
        if (rec.state === "discharged") {
            return days === 1 ? _t("1 day") : _t("%s days", days);
        }
        return "—";
    }

    stayNote(rec) {
        if (rec.state === "draft") {
            return _t("Planned %s", this.formatDate(rec.admission_date));
        }
        if (rec.state === "discharged") {
            return _t("Left %s", this.formatDate(rec.discharge_date));
        }
        if (rec.state === "cancelled") {
            return _t("Cancelled");
        }
        return _t("Since %s", this.formatDate(rec.admission_date));
    }

    /** An admitted patient past their expected discharge date. */
    isOverdue(rec) {
        return rec.state === "admitted" && !!rec.expected_discharge && rec.expected_discharge < todayStr();
    }

    overdueTitle(rec) {
        return _t("Expected discharge was %s", this.formatDate(rec.expected_discharge));
    }

    /** The one-line clinical summary a row/card shows under the patient. */
    summaryOf(rec) {
        return rec.diagnosis || rec.admission_reason || "";
    }

    isOpen(rec) {
        return rec.state === "draft" || rec.state === "admitted";
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    /**
     * Ward and search filters; the status tab only applies to the list
     * (the kanban's lanes are the statuses).
     */
    baseDomain() {
        const domain = [];
        if (this.state.wardFilter !== "all") {
            domain.push(["ward_id", "=", this.state.wardFilter]);
        }
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", "|",
                ["name", "ilike", q],
                ["patient_id", "ilike", q],
                ["doctor_id", "ilike", q],
                ["bed_id", "ilike", q]);
        }
        return domain;
    }

    async loadAdmissions() {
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
            const total = await this.orm.searchCount("hospital.ipd", domain);
            const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
            if (this.state.page > pageCount) this.state.page = pageCount;
            this.state.total = total;
            this.state.admissions = await this.orm.searchRead("hospital.ipd", domain, LIST_FIELDS, {
                order: IPD_ORDER,
                limit: PAGE_SIZE,
                offset: (this.state.page - 1) * PAGE_SIZE,
            });
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load admissions."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    async loadKanban() {
        const domain = this.baseDomain();
        const columns = await Promise.all(KANBAN_STATES.map(async (state) => {
            const stateDomain = [...domain, ["state", "=", state]];
            const [count, rows] = await Promise.all([
                this.orm.searchCount("hospital.ipd", stateDomain),
                this.orm.searchRead("hospital.ipd", stateDomain, LIST_FIELDS, {
                    order: IPD_ORDER,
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
        this.loadAdmissions();
    }

    columnMoreLabel(col) {
        return kanbanMoreLabel(col);
    }

    // ── Filters ───────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.page = 1;
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setStatusFilter(value) {
        this.state.page = 1;
        this.state.statusFilter = value;
        this.loadAdmissions();
    }

    onWardChange(ev) {
        const value = ev.target.value;
        this.state.page = 1;
        this.state.wardFilter = value === "all" ? "all" : Number(value);
        this.loadAdmissions();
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
            this.loadAdmissions();
        }
    }

    nextPage() {
        if (this.state.page < this.pageCount) {
            this.state.page += 1;
            this.loadAdmissions();
        }
    }

    // ── Transitions and the drawer ────────────────────────────────────── //

    async runTransition(id, method) {
        try {
            await this.orm.call("hospital.ipd", method, [id]);
            await this.loadAdmissions();
            if (this.state.selected && this.state.selected.id === id) {
                await this.selectAdmission(id);
            }
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async selectAdmission(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hospital.ipd", [id], DETAIL_FIELDS);
            const [patient] = await this.orm.read("hospital.patient", [rec.patient_id[0]], ["image_1920"], {
                context: { bin_size: true },
            });
            this.state.selectedHasPhoto = !!(patient && patient.image_1920);
            this.state.selected = rec;
            this.state.dischargeDraft = rec.discharge_summary || "";
            this.state.dischargeError = false;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load admission."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    onDischargeDraftInput(ev) {
        this.state.dischargeDraft = ev.target.value;
        this.state.dischargeError = false;
    }

    async dischargePatient() {
        if (!this.state.canDischarge || !this.state.selected) return;
        const id = this.state.selected.id;
        if (!this.state.dischargeDraft.trim()) {
            this.state.dischargeError = _t("Please write a discharge summary before discharging the patient.");
            this.notification.add(
                _t("Please write a discharge summary before discharging the patient."),
                { type: "warning" },
            );
            return;
        }
        this.state.dischargeError = false;
        this.state.discharging = true;
        try {
            await this.orm.write("hospital.ipd", [id], { discharge_summary: this.state.dischargeDraft });
            await this.orm.call("hospital.ipd", "action_discharge", [id]);
            await this.loadAdmissions();
            await this.selectAdmission(id);
        } catch (err) {
            this.notification.add(err.message || _t("Could not discharge the patient."), { type: "danger" });
        } finally {
            this.state.discharging = false;
        }
    }

    // ── Navigation ────────────────────────────────────────────────────── //

    openNewForm() {
        if (!this.state.canAdmit) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.ipd",
            views: [[false, "form"]],
            target: "current",
            context: this.state.wardFilter === "all" ? {} : { default_ward_id: this.state.wardFilter },
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.ipd",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedView() {
        this.action.doAction("medico_hospital_management.action_hospital_ipd");
    }

    viewPrescriptions() {
        return this.viewLinked("action_view_prescriptions");
    }

    viewLabRequests() {
        return this.viewLinked("action_view_lab_requests");
    }

    async viewLinked(actionMethod) {
        if (!this.state.selected) return;
        if (actionMethod === "action_view_invoices" && !this.state.canViewInvoices) {
            return;
        }
        try {
            const result = await this.orm.call("hospital.ipd", actionMethod, [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.IpdBoard", IpdBoard);
