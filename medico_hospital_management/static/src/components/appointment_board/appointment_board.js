/** @odoo-module **/

/**
 * Appointments: a schedule-style list page (shared with OPD Consultations, see
 * scss/list_board.scss) - or a kanban of the same appointments in one lane per
 * status (js/board_kanban.js).
 *
 * Read/act on appointments (status filters, state transitions, starting a
 * consultation) is fully custom; anything not covered here (rescheduling
 * details, editing chief complaint, calendar month view) is one click away
 * via "Advanced View" / a record's own "Open" action, which route to the
 * native list/form/calendar action instead of duplicating it.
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
import { todayStr, shiftDateStr, formatLocalDate, formatFloatTime, pagerRangeLabel } from "../hospital_dashboard/dashboard_common";
import { KANBAN_LIMIT, kanbanCardDate, kanbanMoreLabel, storeViewMode, storedViewMode } from "../../js/board_kanban";

function formatDateHeading(dateStr) {
    const [y, m, d] = dateStr.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    return formatLocalDate(dt, { weekday: "long", month: "long", day: "numeric" });
}

const APPT_TYPE_ICON = {
    opd: "stethoscope",
    followup: "event_available",
    emergency: "emergency",
    procedure: "medical_services",
};

const APPT_TYPE_LABEL = {
    opd: _t("OPD Consultation"),
    followup: _t("Follow-up"),
    emergency: _t("Emergency"),
    procedure: _t("Procedure"),
};

const STATE_LABEL = {
    draft: _t("Scheduled"),
    confirmed: _t("Confirmed"),
    in_progress: _t("In Progress"),
    done: _t("Completed"),
    cancelled: _t("Cancelled"),
};

const STATE_BADGE = {
    draft: "hms-badge-secondary",
    confirmed: "hms-badge-blue",
    in_progress: "hms-badge-amber",
    done: "hms-badge-green",
    cancelled: "hms-badge-rose",
};

const PRIORITY_LABEL = { "0": _t("Normal"), "1": _t("Urgent"), "2": _t("Emergency") };

// Records per page; the pager only appears once a screen holds more than this.
const PAGE_SIZE = 100;

// Kanban: one lane per status; the tone colours the lane's dot (as the badges).
const KANBAN_STATES = ["draft", "confirmed", "in_progress", "done", "cancelled"];
const STATE_TONE = { draft: "muted", confirmed: "blue", in_progress: "amber", done: "green", cancelled: "rose" };

const APPT_FIELDS = [
    "name", "patient_id", "doctor_id", "appointment_time", "appointment_type", "state", "priority",
    "chief_complaint", "appointment_date",
];

const VIEW_KEY = "medico_hospital_management.appointment_board.view";

export class AppointmentBoard extends Component {
    static template = "medico_hospital_management.AppointmentBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            canStart: false,
            canCreate: false,
            date: "",   // empty = no date filter, all records visible
            statusFilter: "all",
            searchQuery: "",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            appointments: [],
            // Kanban: { state, label, tone, rows, count } per status lane.
            columns: [],
            page: 1,
            total: 0,
        });

        this.debouncedLoad = debounce(() => this.loadAppointments(), 300);

        onWillStart(async () => {
            const [canStart, canCreate] = await Promise.all([
                user.checkAccessRight("hospital.opd", "create").catch(() => false),
                user.checkAccessRight("hospital.appointment", "create").catch(() => false),
                this.loadAppointments(),
            ]);
            this.state.canStart = canStart;
            this.state.canCreate = canCreate;
        });
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "draft", label: _t("Scheduled") },
            { value: "confirmed", label: _t("Confirmed") },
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

    formatTime(floatTime) {
        if (floatTime === undefined || floatTime === null || floatTime === false) return "—";
        return formatFloatTime(floatTime);
    }

    typeLabel(t) {
        return APPT_TYPE_LABEL[t] || t || "—";
    }

    typeIcon(t) {
        return APPT_TYPE_ICON[t] || "label";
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
     * sorted by date then time.
     */
    get groups() {
        if (this.hasDateFilter) {
            return [{ key: this.state.date, label: "", rows: this.state.appointments }];
        }
        const groups = [];
        for (const a of this.state.appointments) {
            let group = groups[groups.length - 1];
            if (!group || group.key !== a.appointment_date) {
                group = { key: a.appointment_date, label: this.groupLabel(a.appointment_date), rows: [] };
                groups.push(group);
            }
            group.rows.push(a);
        }
        return groups;
    }

    groupLabel(raw) {
        const [y, m, d] = String(raw).split("-").map(Number);
        const label = formatLocalDate(new Date(y, m - 1, d), { weekday: "short", month: "short", day: "numeric" });
        return raw === todayStr() ? _t("%s · Today", label) : label;
    }

    groupCountLabel(group) {
        return group.rows.length === 1 ? _t("1 appointment") : _t("%s appointments", group.rows.length);
    }

    stateLabel(s) {
        return STATE_LABEL[s] || s;
    }

    stateBadgeClass(s) {
        return STATE_BADGE[s] || "hms-badge-secondary";
    }

    priorityLabel(p) {
        return PRIORITY_LABEL[p] || "";
    }

    isUrgent(p) {
        return p === "1" || p === "2";
    }

    /** Date and search filters; the status tab only applies to the list (kanban lanes are the statuses). */
    baseDomain() {
        const domain = [];
        if (this.state.date) {
            domain.push(["appointment_date", "=", this.state.date]);
        }
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", ["name", "ilike", q], ["patient_id", "ilike", q], ["doctor_id", "ilike", q]);
        }
        return domain;
    }

    get order() {
        return this.state.date ? "appointment_time asc" : "appointment_date desc, appointment_time asc";
    }

    async loadAppointments() {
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
            const total = await this.orm.searchCount("hospital.appointment", domain);
            const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
            if (this.state.page > pageCount) this.state.page = pageCount;
            this.state.total = total;
            const rows = await this.orm.searchRead("hospital.appointment", domain, APPT_FIELDS, {
                order: this.order,
                limit: PAGE_SIZE,
                offset: (this.state.page - 1) * PAGE_SIZE,
            });
            this.state.appointments = rows;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load appointments."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    async loadKanban() {
        const domain = this.baseDomain();
        const columns = await Promise.all(KANBAN_STATES.map(async (state) => {
            const stateDomain = [...domain, ["state", "=", state]];
            const [count, rows] = await Promise.all([
                this.orm.searchCount("hospital.appointment", stateDomain),
                this.orm.searchRead("hospital.appointment", stateDomain, APPT_FIELDS, {
                    order: this.order,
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
        this.loadAppointments();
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
        this.loadAppointments();
    }

    prevDay() {
        this.state.page = 1;
        this.state.date = shiftDateStr(this.state.date || todayStr(), -1);
        this.loadAppointments();
    }

    nextDay() {
        this.state.page = 1;
        this.state.date = shiftDateStr(this.state.date || todayStr(), 1);
        this.loadAppointments();
    }

    clearDate() {
        this.state.page = 1;
        this.state.date = "";
        this.loadAppointments();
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

    get totalLabel() {
        return this.state.total === 1 ? _t("1 appointment") : _t("%s appointments", this.state.total);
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
            this.loadAppointments();
        }
    }

    nextPage() {
        if (this.state.page < this.pageCount) {
            this.state.page += 1;
            this.loadAppointments();
        }
    }

    formatRowDate(raw) {
        if (!raw) return "";
        const [y, m, d] = String(raw).split("-").map(Number);
        return formatLocalDate(new Date(y, m - 1, d), { month: "short", day: "numeric" });
    }

    goToday() {
        this.state.page = 1;
        this.state.date = todayStr();
        this.loadAppointments();
    }

    onDateChange(ev) {
        this.state.page = 1;
        this.state.date = ev.target.value || "";
        this.loadAppointments();
    }

    async runTransition(id, method) {
        try {
            await this.orm.call("hospital.appointment", method, [id]);
            await this.loadAppointments();
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async startConsultation(id) {
        if (!this.state.canStart) return;
        try {
            const result = await this.orm.call("hospital.appointment", "action_create_opd", [id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Could not start consultation."), { type: "danger" });
        }
    }

    openRecord(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.appointment",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openBooking() {
        this.action.doAction("medico_hospital_management.action_appointment_booking");
    }

    openAdvancedView() {
        this.action.doAction("medico_hospital_management.action_hospital_appointment");
    }
}

registry.category("actions").add("medico_hospital_management.AppointmentBoard", AppointmentBoard);
