/** @odoo-module **/

/**
 * Personal Dashboard (client action) - one screen whose content is assembled
 * from the roles the signed-in user actually holds.
 *
 * Note that the module's own ir.access domains already restricts doctors to their
 * own appointments / OPD / IPD / prescriptions / lab requests
 * ("...: Personal Records Only for Doctors"). The explicit doctor_id filters
 * below are therefore belt-and-braces for a plain doctor - but they are what
 * makes the "My ..." panels correct for a Manager, who holds the Doctor group
 * by implication and whose rule grants full access to every record.
 *
 * There is a single dashboard, not one per role: `_loadRoles()` resolves the
 * user's hospital groups, and each role contributes its own KPIs and panels to
 * the page. A user with two roles (e.g. nurse + billing) sees both sets; a
 * Manager, whose group implies the clinical roles, sees them all plus a
 * hospital-wide strip.
 *
 * "Their related records" means two different things depending on the role, so
 * both are honoured:
 *   - A doctor is the employee holding the Doctor hospital role whose
 *     `user_id` is this user, so every doctor panel is filtered by that
 *     employee id - my appointments, my consultations, my prescriptions,
 *     my lab requests.
 *   - The desk roles (reception, nursing, lab, pharmacy, billing) have no
 *     per-user record, so their panels show the work queue their function owns,
 *     narrowed to what the user may actually read: every query is guarded, and
 *     a model the role has no access to simply drops its panel instead of
 *     failing the page.
 */

import { proxy, onWillStart, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { user } from "@web/core/user";
import { formatCurrency } from "@web/core/currency";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import {
    FIXED_PERIOD_DAYS, todayStr, daysAgoStr, shiftDateStr, formatDateLabel,
    dailySeries, sparkline, ratio, HmsDashboardBase, formatLocalDate,
    HOSPITAL_INVOICE_DOMAIN, INVOICE_BUCKET_DOMAIN, INVOICE_BUCKET_LABEL, INVOICE_BUCKET_BADGE,
    HOSPITAL_BILLING_TYPE_LABEL, invoiceBucket,
} from "../hospital_dashboard/dashboard_common";

/** Hospital roles, in the order their panels appear. */
const ROLES = [
    { key: "doctor",       group: "medico_hospital_management.group_hospital_doctor",         label: _t("Doctor"),          icon: "medical_services" },
    { key: "receptionist", group: "medico_hospital_management.group_hospital_receptionist",   label: _t("Receptionist"),    icon: "contact_mail" },
    { key: "nurse",        group: "medico_hospital_management.group_hospital_nurse",          label: _t("Nurse"),           icon: "cardiology" },
    { key: "lab",          group: "medico_hospital_management.group_hospital_lab_technician", label: _t("Lab Technician"),  icon: "science" },
    { key: "pharmacist",   group: "medico_hospital_management.group_hospital_pharmacist",     label: _t("Pharmacist"),      icon: "medical_services" },
    { key: "billing",      group: "medico_hospital_management.group_hospital_billing",        label: _t("Billing Officer"), icon: "payments" },
    { key: "manager",      group: "medico_hospital_management.group_hospital_manager",        label: _t("Manager"),         icon: "security" },
];

const LAB_STATE_LABEL = {
    draft: _t("Draft"), requested: _t("Requested"), sample_collected: _t("Sample collected"),
    in_progress: _t("Processing"), done: _t("Results ready"), cancelled: _t("Cancelled"),
};
const LAB_STATE_BADGE = {
    draft: "hms-badge-secondary", requested: "hms-badge-blue", sample_collected: "hms-badge-amber",
    in_progress: "hms-badge-amber", done: "hms-badge-green", cancelled: "hms-badge-rose",
};
const PRIORITY_LABEL = { "0": _t("Normal"), "1": _t("Urgent"), "2": _t("Emergency") };

export class PersonalDashboard extends HmsDashboardBase {
    static template = "medico_hospital_management.PersonalDashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.setupServices();
        this.user = user;

        this.state = proxy({
            loading: true,
            refreshing: false,

            roles: {},          // { doctor: true, nurse: false, ... }
            doctorId: null,     // employee (doctor) linked to this user, when any
            doctorName: "",

            // ── Doctor ───────────────────────────────────────────────── //
            docApptToday: 0, docApptWeek: 0, docOpd30: 0, docRx30: 0,
            docLabPending: 0, docOnlineUpcoming: 0, docApptSpark: [],
            docToday: [], docRecentOpd: [],

            // ── Reception ────────────────────────────────────────────── //
            recToday: 0, recUnconfirmed: 0, recNewPatients: 0, recMine30: 0, recSpark: [],
            recTodayList: [], recUpcoming: [],

            // ── Nursing ──────────────────────────────────────────────── //
            nurseAdmitted: 0, nurseBedsFree: 0, nurseBedsTotal: 0, nurseOccupancy: 0,
            nurseDischargesToday: 0, nurseWards: [], nurseAdmittedList: [],

            // ── Laboratory ───────────────────────────────────────────── //
            labToCollect: 0, labProcessing: 0, labDoneToday: 0, labUrgent: 0, labQueue: [],

            // ── Pharmacy ─────────────────────────────────────────────── //
            rxToDispense: 0, rxDispensedToday: 0, rxDispensed30: 0, rxQueue: [],

            // ── Billing ──────────────────────────────────────────────── //
            billDraft: 0, billOutstanding: 0, billCollected30: 0, billBilled30: 0,
            billQueue: [],

            // ── Manager strip ────────────────────────────────────────── //
            mgrPatients: 0, mgrApptToday: 0, mgrOccupancy: 0, mgrRevenue30: 0,
        });

        onWillStart(async () => {
            try {
                await this._loadRoles();
                await loadBundle("web.chartjs_lib");
                await this._loadAll();
            } finally {
                this.state.loading = false;
            }
        });
    }

    // ── Roles ─────────────────────────────────────────────────────────── //

    async _loadRoles() {
        const flags = await Promise.all(ROLES.map((r) => user.hasGroup(r.group).catch(() => false)));
        this.state.roles = Object.fromEntries(ROLES.map((r, i) => [r.key, flags[i]]));

        if (this.state.roles.doctor) {
            // A doctor's panels are filtered by their own employee record.
            const [doc] = await this.orm.searchRead(
                "hr.employee", [["user_id", "=", user.userId], ["hospital_role", "=", "doctor"]],
                ["name"], { limit: 1 }
            ).catch(() => []);
            if (doc) {
                this.state.doctorId = doc.id;
                this.state.doctorName = doc.name;
            }
        }
    }

    get activeRoles() {
        return ROLES.filter((r) => this.state.roles[r.key]);
    }

    get hasAnyRole() {
        return this.activeRoles.length > 0;
    }

    /** Doctor panels need the linked record; without it we show a hint instead. */
    get showDoctor() {
        return !!this.state.roles.doctor && !!this.state.doctorId;
    }

    /**
     * Only worth flagging for a real practitioner: a Manager holds the Doctor
     * group by implication, so a missing doctor record is expected for them,
     * not a misconfiguration.
     */
    get doctorUnlinked() {
        return !!this.state.roles.doctor && !this.state.doctorId && !this.state.roles.manager;
    }

    get showReception() { return !!this.state.roles.receptionist; }
    get showNursing()   { return !!this.state.roles.nurse; }
    get showLab()       { return !!this.state.roles.lab; }
    get showPharmacy()  { return !!this.state.roles.pharmacist; }
    get showBilling()   { return !!this.state.roles.billing; }
    get showManager()   { return !!this.state.roles.manager; }

    get greeting() {
        const h = new Date().getHours();
        return h < 12 ? _t("Good morning") : h < 17 ? _t("Good afternoon") : _t("Good evening");
    }

    get todayLong() {
        return formatLocalDate(new Date(), { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async _loadAll() {
        await Promise.all([
            this._loadDoctor(),
            this._loadReception(),
            this._loadNursing(),
            this._loadLab(),
            this._loadPharmacy(),
            this._loadBilling(),
            this._loadManager(),
        ]);
    }

    /** Every query is guarded: a model this role cannot read drops its figure
     *  instead of failing the whole dashboard. */
    _count(model, domain) {
        return this.orm.searchCount(model, domain).catch(() => 0);
    }

    _read(model, domain, fields, opts) {
        return this.orm.searchRead(model, domain, fields, opts).catch(() => []);
    }

    /** hospital_board_stats over hospital invoices (null if unreadable). */
    _invoiceStats(domain) {
        return this.orm.call("account.move", "hospital_board_stats", [], { domain }).catch(() => null);
    }

    async _loadDoctor() {
        if (!this.showDoctor) return;
        const did = this.state.doctorId;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const [todayN, weekN, opd30, rx30, labPending, online, trend, todayList, recentOpd] = await Promise.all([
            this._count("hospital.appointment", [["doctor_id", "=", did], ["appointment_date", "=", today]]),
            this._count("hospital.appointment", [["doctor_id", "=", did], ["appointment_date", ">", today],
                ["appointment_date", "<=", shiftDateStr(today, 7)], ["state", "in", ["draft", "confirmed"]]]),
            this._count("hospital.opd", [["doctor_id", "=", did], ["date", ">=", start]]),
            this._count("hospital.prescription", [["doctor_id", "=", did], ["date", ">=", start]]),
            this._count("hospital.lab.request", [["doctor_id", "=", did],
                ["state", "in", ["draft", "requested", "sample_collected", "in_progress"]]]),
            this._count("hospital.online.consultation", [["doctor_id", "=", did],
                ["state", "in", ["scheduled", "in_progress"]], ["scheduled_datetime", ">=", `${today} 00:00:00`]]),
            this.orm.formattedReadGroup("hospital.appointment",
                [["doctor_id", "=", did], ["appointment_date", ">=", start], ["appointment_date", "<=", today]],
                ["appointment_date:day"], ["__count"], { order: "appointment_date:day asc" }).catch(() => []),
            this._read("hospital.appointment", [["doctor_id", "=", did], ["appointment_date", "=", today]],
                ["name", "patient_id", "appointment_time", "appointment_type", "state", "priority", "chief_complaint"],
                { order: "appointment_time asc", limit: 10 }),
            this._read("hospital.opd", [["doctor_id", "=", did]],
                ["name", "patient_id", "date", "diagnosis", "state"], { order: "date desc, id desc", limit: 6 }),
        ]);
        this.state.docApptToday = todayN;
        this.state.docApptWeek = weekN;
        this.state.docOpd30 = opd30;
        this.state.docRx30 = rx30;
        this.state.docLabPending = labPending;
        this.state.docOnlineUpcoming = online;
        this.state.docApptSpark = sparkline(dailySeries(trend, start, today).values, 15);
        this.state.docToday = todayList;
        this.state.docRecentOpd = recentOpd;
    }

    async _loadReception() {
        if (!this.showReception) return;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const [todayN, unconfirmed, newPatients, mine30, trend, todayList, upcoming] = await Promise.all([
            this._count("hospital.appointment", [["appointment_date", "=", today]]),
            this._count("hospital.appointment", [["appointment_date", ">=", today], ["state", "=", "draft"]]),
            this._count("hospital.patient", [["create_date", ">=", `${today} 00:00:00`]]),
            this._count("hospital.patient", [["create_uid", "=", user.userId], ["create_date", ">=", start]]),
            this.orm.formattedReadGroup("hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", today]],
                ["appointment_date:day"], ["__count"], { order: "appointment_date:day asc" }).catch(() => []),
            this._read("hospital.appointment", [["appointment_date", "=", today]],
                ["name", "patient_id", "doctor_id", "appointment_time", "appointment_type", "state"],
                { order: "appointment_time asc", limit: 10 }),
            this._read("hospital.appointment",
                [["appointment_date", ">", today], ["appointment_date", "<=", shiftDateStr(today, 7)],
                 ["state", "in", ["draft", "confirmed"]]],
                ["name", "patient_id", "doctor_id", "appointment_date", "appointment_time", "state"],
                { order: "appointment_date asc, appointment_time asc", limit: 8 }),
        ]);
        this.state.recToday = todayN;
        this.state.recUnconfirmed = unconfirmed;
        this.state.recNewPatients = newPatients;
        this.state.recMine30 = mine30;
        this.state.recSpark = sparkline(dailySeries(trend, start, today).values, 15);
        this.state.recTodayList = todayList;
        this.state.recUpcoming = upcoming;
    }

    async _loadNursing() {
        if (!this.showNursing) return;
        const today = todayStr();
        const [admitted, free, total, discharges, wards, admittedList] = await Promise.all([
            this._count("hospital.ipd", [["state", "=", "admitted"]]),
            this._count("hospital.bed", [["state", "=", "available"]]),
            this._count("hospital.bed", []),
            this._count("hospital.ipd", [["state", "=", "discharged"], ["discharge_date", ">=", `${today} 00:00:00`]]),
            this._read("hospital.ward", [], ["name", "ward_type", "total_beds", "occupied_beds", "available_beds", "occupancy_rate"],
                { order: "name asc", limit: 8 }),
            this._read("hospital.ipd", [["state", "=", "admitted"]],
                ["name", "patient_id", "doctor_id", "ward_id", "bed_id", "days_admitted"],
                { order: "admission_date desc", limit: 8 }),
        ]);
        this.state.nurseAdmitted = admitted;
        this.state.nurseBedsFree = free;
        this.state.nurseBedsTotal = total;
        this.state.nurseOccupancy = ratio(total - free, total);
        this.state.nurseDischargesToday = discharges;
        this.state.nurseWards = wards;
        this.state.nurseAdmittedList = admittedList;
    }

    async _loadLab() {
        if (!this.showLab) return;
        const today = todayStr();
        const open = ["draft", "requested", "sample_collected", "in_progress"];
        const [toCollect, processing, doneToday, urgent, queue] = await Promise.all([
            this._count("hospital.lab.request", [["state", "=", "requested"]]),
            this._count("hospital.lab.request", [["state", "in", ["sample_collected", "in_progress"]]]),
            this._count("hospital.lab.request", [["state", "=", "done"], ["result_date", "=", today]]),
            this._count("hospital.lab.request", [["priority", "in", ["1", "2"]], ["state", "in", open]]),
            this._read("hospital.lab.request", [["state", "in", open]],
                ["name", "patient_id", "doctor_id", "date", "state", "priority"],
                { order: "priority desc, date asc", limit: 10 }),
        ]);
        this.state.labToCollect = toCollect;
        this.state.labProcessing = processing;
        this.state.labDoneToday = doneToday;
        this.state.labUrgent = urgent;
        this.state.labQueue = queue;
    }

    async _loadPharmacy() {
        if (!this.showPharmacy) return;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const [toDispense, dispensedToday, dispensed30, queue] = await Promise.all([
            this._count("hospital.prescription", [["state", "=", "confirmed"]]),
            this._count("hospital.prescription", [["state", "=", "dispensed"], ["date", "=", today]]),
            this._count("hospital.prescription", [["state", "=", "dispensed"], ["date", ">=", start]]),
            this._read("hospital.prescription", [["state", "=", "confirmed"]],
                ["name", "patient_id", "doctor_id", "date"], { order: "date asc", limit: 10 }),
        ]);
        this.state.rxToDispense = toDispense;
        this.state.rxDispensedToday = dispensedToday;
        this.state.rxDispensed30 = dispensed30;
        this.state.rxQueue = queue;
    }

    async _loadBilling() {
        if (!this.showBilling) return;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const [all, recent, queue] = await Promise.all([
            this._invoiceStats([]),
            this._invoiceStats([["date", ">=", start], ["date", "<=", today]]),
            // Drafts to confirm and confirmed invoices still awaiting payment.
            this._read("account.move",
                [...HOSPITAL_INVOICE_DOMAIN, "|", ...INVOICE_BUCKET_DOMAIN.draft, "&", ...INVOICE_BUCKET_DOMAIN.unpaid],
                ["name", "hospital_patient_id", "invoice_date", "hospital_billing_type", "state", "payment_state",
                 "amount_residual", "amount_total", "currency_id"],
                { order: "invoice_date desc, id desc", limit: 10 }),
        ]);
        this.state.billDraft = all ? all.buckets.draft.count : 0;
        this.state.billOutstanding = all ? all.outstanding : 0;
        this.state.billCollected30 = recent ? recent.collected : 0;
        this.state.billBilled30 = recent ? recent.billed : 0;
        this.state.billQueue = queue;
    }

    async _loadManager() {
        if (!this.showManager) return;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const [patients, apptToday, beds, freeBeds, revenue] = await Promise.all([
            this._count("hospital.patient", []),
            this._count("hospital.appointment", [["appointment_date", "=", today]]),
            this._count("hospital.bed", []),
            this._count("hospital.bed", [["state", "=", "available"]]),
            this._invoiceStats([["date", ">=", start], ["date", "<=", today]]),
        ]);
        this.state.mgrPatients = patients;
        this.state.mgrApptToday = apptToday;
        this.state.mgrOccupancy = ratio(beds - freeBeds, beds);
        this.state.mgrRevenue30 = revenue ? revenue.billed : 0;
    }

    async refresh() {
        this.state.refreshing = true;
        try {
            await this._loadAll();
        } finally {
            this.state.refreshing = false;
        }
    }

    // ── KPIs (assembled from the active roles) ────────────────────────── //

    get kpis() {
        const s = this.state;
        const today = todayStr();
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        const list = [];

        if (this.showDoctor) {
            const did = s.doctorId;
            list.push({
                id: "doc-today", label: _t("My Appointments Today"), value: s.docApptToday,
                model: "hospital.appointment", domain: [["doctor_id", "=", did], ["appointment_date", "=", today]],
                spark: s.docApptSpark, footer: _t("%s booked over the next 7 days", s.docApptWeek),
                footerHint: _t("Your own schedule only"),
            });
            list.push({
                id: "doc-opd", label: _t("My Consultations (30 days)"), value: s.docOpd30,
                model: "hospital.opd", domain: [["doctor_id", "=", did], ["date", ">=", start]],
                footer: _t("%s prescriptions written", s.docRx30), footerHint: _t("OPD visits you recorded"),
            });
            list.push({
                id: "doc-lab", label: _t("My Lab Requests Open"), value: s.docLabPending,
                model: "hospital.lab.request",
                domain: [["doctor_id", "=", did], ["state", "in", ["draft", "requested", "sample_collected", "in_progress"]]],
                footer: _t("Awaiting sample or results"), footerHint: _t("Requests you raised"),
            });
            if (s.docOnlineUpcoming) {
                list.push({
                    id: "doc-online", label: _t("My Video Consultations"), value: s.docOnlineUpcoming,
                    model: "hospital.online.consultation",
                    domain: [["doctor_id", "=", did], ["state", "in", ["scheduled", "in_progress"]]],
                    footer: _t("Scheduled from today onward"), footerHint: _t("Your online consultations"),
                });
            }
        }

        if (this.showReception) {
            list.push({
                id: "rec-today", label: _t("Appointments Today"), value: s.recToday,
                model: "hospital.appointment", domain: [["appointment_date", "=", today]],
                spark: s.recSpark, footer: _t("%s still to confirm", s.recUnconfirmed), footerHint: _t("Front-desk schedule"),
            });
            list.push({
                id: "rec-new", label: _t("Patients Registered Today"), value: s.recNewPatients,
                model: "hospital.patient", domain: [["create_date", ">=", `${today} 00:00:00`]],
                footer: _t("%s registered by you in 30 days", s.recMine30), footerHint: _t("New patient records"),
            });
        }

        if (this.showNursing) {
            list.push({
                id: "nur-admitted", label: _t("Patients Admitted"), value: s.nurseAdmitted,
                model: "hospital.ipd", domain: [["state", "=", "admitted"]],
                progress: s.nurseOccupancy, footer: _t("%s%% of beds occupied", s.nurseOccupancy),
                footerHint: _t("%s of %s beds free", s.nurseBedsFree, s.nurseBedsTotal),
            });
            list.push({
                id: "nur-disch", label: _t("Discharges Today"), value: s.nurseDischargesToday,
                model: "hospital.ipd", domain: [["state", "=", "discharged"]],
                footer: _t("Beds released today"), footerHint: _t("Ward turnover"),
            });
        }

        if (this.showLab) {
            list.push({
                id: "lab-collect", label: _t("Samples To Collect"), value: s.labToCollect,
                model: "hospital.lab.request", domain: [["state", "=", "requested"]],
                footer: _t("%s urgent in the queue", s.labUrgent), footerHint: _t("Requested, not yet collected"),
            });
            list.push({
                id: "lab-proc", label: _t("Tests Processing"), value: s.labProcessing,
                model: "hospital.lab.request", domain: [["state", "in", ["sample_collected", "in_progress"]]],
                footer: _t("%s results released today", s.labDoneToday), footerHint: _t("In the lab right now"),
            });
        }

        if (this.showPharmacy) {
            list.push({
                id: "rx-queue", label: _t("Prescriptions To Dispense"), value: s.rxToDispense,
                model: "hospital.prescription", domain: [["state", "=", "confirmed"]],
                footer: _t("%s dispensed today", s.rxDispensedToday), footerHint: _t("Confirmed, awaiting pharmacy"),
            });
            list.push({
                id: "rx-30", label: _t("Dispensed (30 days)"), value: s.rxDispensed30,
                model: "hospital.prescription", domain: [["state", "=", "dispensed"], ["date", ">=", start]],
                footer: _t("Completed by the pharmacy"), footerHint: _t("Rolling 30-day total"),
            });
        }

        if (this.showBilling) {
            list.push({
                id: "bill-out", label: _t("Outstanding"), value: this.formatCurrency(s.billOutstanding), money: true,
                model: "account.move", domain: INVOICE_BUCKET_DOMAIN.unpaid,
                footer: _t("%s draft invoices to confirm", s.billDraft), footerHint: _t("Amount due on confirmed invoices"),
            });
            list.push({
                id: "bill-30", label: _t("Collected (30 days)"), value: this.formatCurrency(s.billCollected30), money: true,
                model: "account.move", domain: [["date", ">=", start], ["date", "<=", today], ...INVOICE_BUCKET_DOMAIN.paid],
                footer: _t("%s billed over 30 days", this.formatCurrency(s.billBilled30)), footerHint: _t("Payments on invoices of the last 30 days"),
            });
        }

        return list;
    }

    get managerKpis() {
        if (!this.showManager) return [];
        const s = this.state;
        const start = daysAgoStr(FIXED_PERIOD_DAYS);
        return [
            { id: "mgr-pat", label: _t("Patients"), value: this.formatNumber(s.mgrPatients), model: "hospital.patient",
              footer: _t("All registered patients"), footerHint: _t("Hospital-wide") },
            { id: "mgr-appt", label: _t("Appointments Today"), value: s.mgrApptToday, model: "hospital.appointment",
              domain: [["appointment_date", "=", todayStr()]], footer: _t("Across every doctor"), footerHint: _t("Hospital-wide") },
            { id: "mgr-occ", label: _t("Bed Occupancy"), value: `${s.mgrOccupancy}%`, model: "hospital.bed",
              progress: s.mgrOccupancy, footer: _t("Occupied share of all beds"), footerHint: _t("Hospital-wide") },
            { id: "mgr-rev", label: _t("Billed (30 days)"), value: this.formatCurrency(s.mgrRevenue30), money: true,
              model: "account.move", domain: [["date", ">=", start], ["state", "=", "posted"], ["payment_state", "!=", "reversed"]],
              footer: _t("Confirmed invoices only"), footerHint: _t("Hospital-wide") },
        ];
    }

    // ── Formatting ────────────────────────────────────────────────────── //

    labStateLabel(s) { return LAB_STATE_LABEL[s] || s; }
    labStateBadge(s) { return LAB_STATE_BADGE[s] || "hms-badge-secondary"; }
    invoiceStateLabel(inv) { return INVOICE_BUCKET_LABEL[invoiceBucket(inv.state, inv.payment_state)]; }
    invoiceStateBadge(inv) { return INVOICE_BUCKET_BADGE[invoiceBucket(inv.state, inv.payment_state)] || "hms-badge-secondary"; }
    billingTypeLabel(t) { return HOSPITAL_BILLING_TYPE_LABEL[t] || t || "—"; }
    invoiceAmountDue(inv) {
        // A draft owes its whole total once confirmed; amount_residual is
        // only meaningful on a posted invoice.
        const amount = inv.state === "posted" ? inv.amount_residual : inv.amount_total;
        return formatCurrency(amount || 0, (inv.currency_id && inv.currency_id[0]) || user.activeCompany.currency_id);
    }
    priorityLabel(p) { return PRIORITY_LABEL[p] || PRIORITY_LABEL["0"]; }
    isUrgent(p) { return p === "1" || p === "2"; }

    opdStateBadge(state) {
        return { draft: "hms-badge-secondary", in_progress: "hms-badge-amber",
                 done: "hms-badge-green", cancelled: "hms-badge-rose" }[state] || "hms-badge-secondary";
    }

    opdStateLabel(state) {
        return { draft: _t("Draft"), in_progress: _t("In Progress"), done: _t("Completed"), cancelled: _t("Cancelled") }[state] || state;
    }

    formatDate(raw) {
        return raw ? formatDateLabel(String(raw)) : "—";
    }

    /** Opens this doctor's full appointment list. */
    openMySchedule() {
        this.openModel("hospital.appointment", [["doctor_id", "=", this.state.doctorId]], _t("My appointments"));
    }
}

registry.category("actions").add("medico_hospital_management.PersonalDashboard", PersonalDashboard);
