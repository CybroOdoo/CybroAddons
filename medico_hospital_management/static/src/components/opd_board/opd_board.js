/** @odoo-module **/

/**
 * OPD Consultations: a schedule-style list page (shared with Appointments,
 * see scss/list_board.scss) - visits grouped by date, the next step inline on
 * each row - or a kanban of the same visits in one column per status. Both
 * open a detail drawer with the visit's vitals and clinical notes.
 *
 * Same scope boundary as PatientBoard/AppointmentBoard: state transitions
 * and clinical quick-actions (prescription/lab/bill creation) are custom
 * and call the model's own existing action_* methods via orm.call; a full
 * edit of vitals/diagnosis/treatment still routes to the native form.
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
import { todayStr, shiftDateStr, formatLocalDate, pagerRangeLabel } from "../hospital_dashboard/dashboard_common";
import { KANBAN_LIMIT, kanbanCardDate, kanbanMoreLabel, storeViewMode, storedViewMode } from "../../js/board_kanban";

function formatDateHeading(dateStr) {
    const [y, m, d] = dateStr.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    return formatLocalDate(dt, { weekday: "long", month: "long", day: "numeric" });
}

const STATE_LABEL = { draft: _t("Draft"), in_progress: _t("In Progress"), done: _t("Completed"), cancelled: _t("Cancelled") };
const STATE_BADGE = {
    draft: "hms-badge-secondary",
    in_progress: "hms-badge-amber",
    done: "hms-badge-green",
    cancelled: "hms-badge-rose",
};

const DETAIL_FIELDS = [
    "name", "patient_id", "doctor_id", "date", "state",
    "chief_complaint", "symptoms", "diagnosis", "treatment_plan", "follow_up_date", "notes",
    "temperature", "blood_pressure_systolic", "blood_pressure_diastolic", "pulse_rate",
    "respiratory_rate", "oxygen_saturation", "weight", "height", "bmi",
    "prescription_count", "lab_request_count", "invoice_count",
];

// Records per page; the pager only appears once a screen holds more than this.
const PAGE_SIZE = 100;

// Kanban: one lane per status; the tone colours the lane's dot.
const KANBAN_STATES = ["draft", "in_progress", "done", "cancelled"];
const STATE_TONE = { draft: "muted", in_progress: "amber", done: "green", cancelled: "rose" };

const OPD_LIST_FIELDS = [
    "name", "patient_id", "doctor_id", "state", "chief_complaint", "diagnosis", "date",
    "prescription_count", "lab_request_count",
];
// Newest days first; within a day, in the order patients came in.
const OPD_ORDER = "date desc, id asc";

const VIEW_KEY = "medico_hospital_management.opd_board.view";

export class OpdBoard extends Component {
    static template = "medico_hospital_management.OpdBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    get totalLabel() {
        return this.countLabel(this.state.total);
    }

    countLabel(n) {
        return n === 1 ? _t("1 consultation") : _t("%s consultations", n);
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
            // Doctors can resume a draft/in-progress visit in the Consultation window.
            canConsult: false,
            date: "",   // empty = no date filter, all records visible
            statusFilter: "all",
            searchQuery: "",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            consultations: [],
            // Kanban: { state, label, tone, rows, count } per status lane.
            columns: [],
            page: 1,
            total: 0,
            selected: null,
            selectedLoading: false,
            // Whether the selected visit's patient has a photo (else initials).
            selectedHasPhoto: false,
        });

        this.debouncedLoad = debounce(() => this.loadConsultations(), 300);

        onWillStart(async () => {
            const [isBilling, canReadMove, canConsult] = await Promise.all([
                user.hasGroup("medico_hospital_management.group_hospital_billing")
                    .then(async (isB) => isB || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                user.checkAccessRight("account.move", "read").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_doctor")
                    .then(async (isDoc) => isDoc || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                this.loadConsultations(),
            ]);
            this.state.canViewInvoices = isBilling && canReadMove;
            this.state.canConsult = canConsult;
        });
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "draft", label: _t("Draft") },
            { value: "in_progress", label: _t("In Progress") },
            { value: "done", label: _t("Completed") },
            { value: "cancelled", label: _t("Cancelled") },
        ];
    }

    get dateHeading() {
        return this.state.date ? formatDateHeading(this.state.date) : _t("All Dates");
    }

    get hasDateFilter() {
        return !!this.state.date;
    }

    get isToday() {
        return this.state.date === todayStr();
    }

    patientAvatarUrl(rec) {
        return `/web/image/hospital.patient/${rec.patient_id[0]}/image_1920/112x112`;
    }

    /** Up to two initials for the patient avatar. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    /**
     * Rows grouped under date headings while browsing all dates (one group,
     * without a heading, when a single day is picked). Rows already arrive
     * sorted by date.
     */
    get groups() {
        if (this.hasDateFilter) {
            return [{ key: this.state.date, label: "", rows: this.state.consultations }];
        }
        const groups = [];
        for (const c of this.state.consultations) {
            let group = groups[groups.length - 1];
            if (!group || group.key !== c.date) {
                group = { key: c.date, label: this.groupLabel(c.date), rows: [] };
                groups.push(group);
            }
            group.rows.push(c);
        }
        return groups;
    }

    groupLabel(raw) {
        const [y, m, d] = String(raw).split("-").map(Number);
        const label = formatLocalDate(new Date(y, m - 1, d), { weekday: "short", month: "short", day: "numeric" });
        return raw === todayStr() ? _t("%s · Today", label) : label;
    }

    /** Draft / in-progress visits can still be charted. */
    isOpen(c) {
        return c.state === "draft" || c.state === "in_progress";
    }

    stateLabel(s) {
        return STATE_LABEL[s] || s;
    }

    stateBadgeClass(s) {
        return STATE_BADGE[s] || "hms-badge-secondary";
    }

    /** Date and search filters; the status tab only applies to the list (kanban columns are the statuses). */
    baseDomain() {
        const domain = [];
        if (this.state.date) {
            domain.push(["date", "=", this.state.date]);
        }
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", ["name", "ilike", q], ["patient_id", "ilike", q], ["doctor_id", "ilike", q]);
        }
        return domain;
    }

    async loadConsultations() {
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
            const total = await this.orm.searchCount("hospital.opd", domain);
            const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
            if (this.state.page > pageCount) this.state.page = pageCount;
            this.state.total = total;
            const rows = await this.orm.searchRead("hospital.opd", domain, OPD_LIST_FIELDS, {
                order: OPD_ORDER,
                limit: PAGE_SIZE,
                offset: (this.state.page - 1) * PAGE_SIZE,
            });
            this.state.consultations = rows;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load consultations."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    async loadKanban() {
        const domain = this.baseDomain();
        const columns = await Promise.all(KANBAN_STATES.map(async (state) => {
            const stateDomain = [...domain, ["state", "=", state]];
            const [count, rows] = await Promise.all([
                this.orm.searchCount("hospital.opd", stateDomain),
                this.orm.searchRead("hospital.opd", stateDomain, OPD_LIST_FIELDS, {
                    order: OPD_ORDER,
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
        this.loadConsultations();
    }

    cardDate(raw) {
        return kanbanCardDate(raw);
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
        this.loadConsultations();
    }

    prevDay() {
        this.state.page = 1;
        this.state.date = shiftDateStr(this.state.date || todayStr(), -1);
        this.loadConsultations();
    }

    nextDay() {
        this.state.page = 1;
        this.state.date = shiftDateStr(this.state.date || todayStr(), 1);
        this.loadConsultations();
    }

    clearDate() {
        this.state.page = 1;
        this.state.date = "";
        this.loadConsultations();
    }

    get pageCount() {
        return Math.max(1, Math.ceil(this.state.total / PAGE_SIZE));
    }

    get hasPager() {
        return !this.isKanban && this.state.total > PAGE_SIZE;
    }

    get pageStart() {
        return this.state.total ? (this.state.page - 1) * PAGE_SIZE + 1 : 0;
    }

    get pagerRange() {
        return pagerRangeLabel(this.pageStart, this.pageEnd, this.state.total);
    }

    get pageEnd() {
        return Math.min(this.state.total, this.state.page * PAGE_SIZE);
    }

    prevPage() {
        if (this.state.page > 1) {
            this.state.page -= 1;
            this.loadConsultations();
        }
    }

    nextPage() {
        if (this.state.page < this.pageCount) {
            this.state.page += 1;
            this.loadConsultations();
        }
    }

    formatRowDate(raw) {
        if (!raw) return "";
        const [y, m, d] = String(raw).split("-").map(Number);
        return formatLocalDate(new Date(y, m - 1, d), { month: "short", day: "numeric", year: "numeric" });
    }

    goToday() {
        this.state.page = 1;
        this.state.date = todayStr();
        this.loadConsultations();
    }

    onDateChange(ev) {
        this.state.page = 1;
        this.state.date = ev.target.value || "";
        this.loadConsultations();
    }

    async runTransition(id, method) {
        try {
            await this.orm.call("hospital.opd", method, [id]);
            await this.loadConsultations();
            if (this.state.selected && this.state.selected.id === id) {
                await this.selectConsultation(id);
            }
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async selectConsultation(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hospital.opd", [id], DETAIL_FIELDS);
            const [patient] = await this.orm.read("hospital.patient", [rec.patient_id[0]], ["image_1920"], {
                context: { bin_size: true },
            });
            this.state.selectedHasPhoto = !!(patient && patient.image_1920);
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load consultation."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    /** Doctors chart a new visit in the Consultation window; others get the form. */
    openNewForm() {
        if (this.state.canConsult) {
            this.openConsultation();
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.opd",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.opd",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openConsultation(id) {
        this.action.doAction({
            type: "ir.actions.client",
            tag: "medico_hospital_management.Consultation",
            name: _t("Consultation"),
            params: id ? { opd_id: id } : {},
        });
    }

    openAdvancedView() {
        this.action.doAction("medico_hospital_management.action_hospital_opd");
    }

    async viewLinked(actionMethod) {
        if (!this.state.selected) return;
        if (actionMethod === "action_view_invoices" && !this.state.canViewInvoices) {
            return;
        }
        try {
            const result = await this.orm.call("hospital.opd", actionMethod, [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.OpdBoard", OpdBoard);
