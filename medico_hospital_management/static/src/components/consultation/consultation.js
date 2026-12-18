/** @odoo-module **/

/**
 * Doctor Consulting Window: one continuous screen to pick a patient, chart
 * vitals and assessment, prescribe medicines and save, with a live preview
 * of the prescription that will be created.
 *
 * Saving goes through hospital.opd.save_consultation, which writes the
 * visit, its draft prescription and the medicine lines in one transaction
 * (see models/hospital_opd.py). Opened with params.opd_id (OPD board
 * "Consult" button, or the form's action_open_consultation) it resumes that
 * visit instead of starting a new one; open (draft / in progress) visits can
 * also be picked on the screen itself.
 */

import { Component, onWillStart, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { todayStr, formatLocalDate, formatFloatTime } from "../hospital_dashboard/dashboard_common";

// Vitals: [field, label, unit, input step]
const VITALS = [
    ["temperature", _t("Temperature"), "°C", "0.1"],
    ["blood_pressure_systolic", _t("BP systolic"), "mmHg", "1"],
    ["blood_pressure_diastolic", _t("BP diastolic"), "mmHg", "1"],
    ["pulse_rate", _t("Pulse"), "bpm", "1"],
    ["respiratory_rate", _t("Respiration"), "/min", "1"],
    ["oxygen_saturation", _t("SpO₂"), "%", "0.1"],
    ["weight", _t("Weight"), "kg", "0.1"],
    ["height", _t("Height"), "cm", "0.1"],
];

// Assessment: [field, label, placeholder, rows]
const ASSESSMENT = [
    ["chief_complaint", _t("Chief complaint"), _t("Why the patient came in today, in their words"), 2],
    ["symptoms", _t("Symptoms & current assessment"), _t("Onset, duration, severity, examination findings…"), 3],
    ["diagnosis", _t("Diagnosis"), _t("Working or confirmed diagnosis"), 2],
    ["treatment_plan", _t("Treatment plan"), _t("Advice, procedures, referrals…"), 2],
];

const FREQUENCIES = [
    ["once", _t("Once daily")],
    ["twice", _t("Twice daily")],
    ["thrice", _t("Three times daily")],
    ["four", _t("Four times daily")],
    ["sos", _t("As needed (SOS)")],
    ["other", _t("Other")],
];

const ROUTES = [
    ["oral", _t("Oral")],
    ["iv", _t("Intravenous")],
    ["im", _t("Intramuscular")],
    ["sc", _t("Subcutaneous")],
    ["topical", _t("Topical")],
    ["inhaled", _t("Inhaled")],
];

const GENDER_LABEL = { male: _t("Male"), female: _t("Female"), other: _t("Other") };

const OPD_STATE_LABEL = { draft: _t("Draft"), in_progress: _t("In progress") };
const OPEN_VISIT_FIELDS = ["name", "date", "state", "patient_id", "doctor_id", "chief_complaint"];

const PATIENT_FIELDS = [
    "name", "patient_ref", "age", "gender", "blood_group", "phone", "allergies", "chronic_diseases",
    // read with bin_size: a size label (or false) says whether a photo exists
    "image_1920",
];

function emptyForm() {
    const form = { follow_up_date: "", notes: "" };
    for (const [field] of VITALS) form[field] = "";
    for (const [field] of ASSESSMENT) form[field] = "";
    return form;
}

let lineKey = 0;

export class Consultation extends Component {
    static template = "medico_hospital_management.Consultation";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);
        this.chartRef = signal.ref();

        this.vitals = VITALS;
        this.assessment = ASSESSMENT;
        this.frequencies = FREQUENCIES;
        this.routes = ROUTES;

        this.state = proxy({
            loading: true,
            saving: false,
            // The logged-in user's own doctor profile; users without one
            // (e.g. a hospital manager) pick the consulting doctor instead.
            ownDoctorId: null,
            doctors: [],
            doctorId: null,
            queue: [],
            // Draft / in-progress visits not reached through today's queue.
            openVisits: [],
            patientQuery: "",
            patientResults: [],
            patientSearching: false,
            patient: null,
            history: [],
            // The chosen patient's open visits, offered in the visit selector.
            patientVisits: [],
            appointment: null,
            opd: null, // { id, name, state } once this visit exists
            form: emptyForm(),
            lines: [],
            prescriptionNotes: "",
            medQuery: "",
            medResults: [],
            medSearching: false,
            lastSaved: null,

            // ── Referral ──────────────────────────────────────────────── //
            canRefer: false,
            showReferralModal: false,
            referralSaving: false,
            allSpecializations: [],
            referralDoctors: [],
            referralForm: {
                specializationId: null,
                doctorId: null,
                priority: "0",
                reason: "",
            },
            referralSuccessMsg: "",
        });

        this.debouncedPatientSearch = debounce(() => this.searchPatients(), 250);
        this.debouncedMedSearch = debounce(() => this.searchMedicines(), 250);

        onWillStart(() => this.load());
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async load() {
        try {
            const [isDoc, isMgr, isSystem] = await Promise.all([
                user.hasGroup("medico_hospital_management.group_hospital_doctor").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_manager").catch(() => false),
                user.hasGroup("base.group_system").catch(() => false),
            ]);
            this.state.canRefer = Boolean(isDoc || isMgr || isSystem || user.isAdmin);

            const [own] = await this.orm.searchRead(
                "hr.employee", [["user_id", "=", user.userId], ["hospital_role", "=", "doctor"]],
                ["name"], { limit: 1 }
            );
            if (own) {
                this.state.ownDoctorId = own.id;
                this.state.doctorId = own.id;
                this.state.doctors = [own];
            } else {
                this.state.doctors = await this.orm.searchRead(
                    "hr.employee", [["hospital_role", "=", "doctor"]], ["name"], { order: "name" }
                );
            }
            const opdId = this.props.action.params?.opd_id
                || (this.props.action.context?.active_model === "hospital.opd" && this.props.action.context.active_id);
            if (opdId) {
                await this.resume(opdId);
            }
            await this.loadQueue();
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load the consultation."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    /** Today's appointments for the consulting doctor that still need seeing, and their open visits. */
    async loadQueue() {
        if (!this.state.doctorId) {
            this.state.queue = [];
            await this.loadOpenVisits();
            return;
        }
        this.state.queue = await this.orm.searchRead(
            "hospital.appointment",
            [
                ["doctor_id", "=", this.state.doctorId],
                ["appointment_date", "=", todayStr()],
                ["state", "in", ["draft", "confirmed", "in_progress"]],
            ],
            ["name", "patient_id", "appointment_time", "chief_complaint", "state", "priority", "opd_id"],
            { order: "appointment_time, id" }
        );
        await this.loadOpenVisits();
    }

    /** Domain of the open visits shown here: the consulting doctor's, or everyone's until one is picked. */
    openVisitDomain(extra = []) {
        const domain = [["state", "in", ["draft", "in_progress"]], ...extra];
        if (this.state.doctorId) {
            domain.push(["doctor_id", "=", this.state.doctorId]);
        }
        return domain;
    }

    async loadOpenVisits() {
        const visits = await this.orm.searchRead("hospital.opd", this.openVisitDomain(), OPEN_VISIT_FIELDS, {
            order: "date desc, id desc",
            limit: 40,
        });
        // Visits started from a queued appointment already show in the queue.
        const queued = new Set(this.state.queue.filter((a) => a.opd_id).map((a) => a.opd_id[0]));
        this.state.openVisits = visits.filter((v) => !queued.has(v.id));
    }

    async resume(opdId) {
        const data = await this.orm.call("hospital.opd", "get_consultation_data", [[opdId]]);
        if (data.state === "done" || data.state === "cancelled") {
            this.notification.add(_t("%s is already closed; open it from the OPD board to review it.", data.name), {
                type: "warning",
            });
            return;
        }
        const doctorChanged = this.state.doctorId !== data.doctor_id;
        this.resetForm();
        this.state.opd = { id: data.id, name: data.name, state: data.state };
        this.state.doctorId = data.doctor_id;
        for (const [field, value] of Object.entries(data.values)) {
            this.state.form[field] = value === false || value === 0 ? "" : value;
        }
        this.state.prescriptionNotes = data.prescription_notes;
        this.state.lines = data.lines.map((line) => ({ key: ++lineKey, ...line, dosage: line.dosage || "", instructions: line.instructions || "", duration_days: line.duration_days || "" }));
        await this.setPatient(data.patient_id);
        if (data.appointment_id) {
            const [appt] = await this.orm.read("hospital.appointment", [data.appointment_id], ["name", "appointment_time"]);
            this.state.appointment = appt || null;
        }
        if (doctorChanged && !this.state.loading) {
            // A visit of another doctor: the queue follows the visit's doctor.
            await this.loadQueue();
        }
    }

    // ── Doctor ────────────────────────────────────────────────────────── //

    get isOwnDoctor() {
        return !!this.state.ownDoctorId;
    }

    get doctorName() {
        const doctor = this.state.doctors.find((d) => d.id === this.state.doctorId);
        return doctor ? doctor.name : "";
    }

    async onDoctorChange(ev) {
        this.state.doctorId = Number(ev.target.value) || null;
        this.state.appointment = null;
        await this.loadQueue();
    }

    // ── Patient ───────────────────────────────────────────────────────── //

    onPatientInput(ev) {
        this.state.patientQuery = ev.target.value;
        this.debouncedPatientSearch();
    }

    async searchPatients() {
        const q = this.state.patientQuery.trim();
        if (!q) {
            this.state.patientResults = [];
            return;
        }
        this.state.patientSearching = true;
        try {
            // Name is prefix-matched, reference/phone substring-matched -
            // same rule as Book Appointment's patient search.
            this.state.patientResults = await this.orm.searchRead(
                "hospital.patient",
                ["|", "|", ["name", "=ilike", q + "%"], ["patient_ref", "ilike", q], ["phone", "ilike", q]],
                ["name", "patient_ref", "age", "gender", "phone"],
                { limit: 8, order: "name" }
            );
        } finally {
            this.state.patientSearching = false;
        }
    }

    async setPatient(patientId) {
        const [[patient], history, patientVisits] = await Promise.all([
            this.orm.read("hospital.patient", [patientId], PATIENT_FIELDS, { context: { bin_size: true } }),
            this.orm.searchRead(
                "hospital.opd",
                [["patient_id", "=", patientId], ["state", "=", "done"]],
                ["name", "date", "diagnosis", "doctor_id"],
                { order: "date desc, id desc", limit: 3 }
            ),
            this.orm.searchRead("hospital.opd", this.openVisitDomain([["patient_id", "=", patientId]]),
                OPEN_VISIT_FIELDS, { order: "date desc, id desc" }),
        ]);
        this.state.patient = patient;
        this.state.history = history;
        this.state.patientVisits = patientVisits;
        this.state.patientQuery = "";
        this.state.patientResults = [];
    }

    /**
     * Pick a patient from search. Today's appointment with this doctor is
     * linked if there is one; otherwise an open visit is continued rather
     * than starting a second one (the visit selector can still start anew).
     */
    async pickPatient(patientId) {
        const appt = this.state.queue.find((a) => a.patient_id[0] === patientId);
        if (appt) {
            await this.pickAppointment(appt);
            return;
        }
        this.state.appointment = null;
        await this.setPatient(patientId);
        const [latest] = this.state.patientVisits;
        if (latest) {
            await this.resume(latest.id);
            this.notification.add(_t("Continuing open visit %s.", latest.name), { type: "info" });
        }
    }

    /** The visit selector: an open visit to continue, or "new" for a fresh one. */
    async onVisitChange(ev) {
        const value = ev.target.value;
        if (value === "new") {
            const patientId = this.state.patient.id;
            this.resetForm();
            await this.setPatient(patientId);
        } else {
            await this.resume(Number(value));
        }
    }

    visitLabel(visit) {
        const parts = [visit.name, this.formatDate(visit.date), OPD_STATE_LABEL[visit.state] || ""];
        // Only worth saying when the list spans several doctors.
        if (!this.state.doctorId && visit.doctor_id) parts.push(visit.doctor_id[1]);
        return parts.filter(Boolean).join(" · ");
    }

    opdStateLabel(state) {
        return OPD_STATE_LABEL[state] || "";
    }

    /** "Today" for today's visits, else the short date. */
    visitDay(visit) {
        return visit.date === todayStr() ? _t("Today") : this.formatDate(visit.date);
    }

    async pickAppointment(appt) {
        if (appt.opd_id) {
            // Already started from this appointment: carry on with that visit.
            await this.resume(appt.opd_id[0]);
            return;
        }
        if (this.state.opd) {
            this.resetForm();
        }
        this.state.appointment = { id: appt.id, name: appt.name, appointment_time: appt.appointment_time };
        if (!this.state.form.chief_complaint && appt.chief_complaint) {
            this.state.form.chief_complaint = appt.chief_complaint;
        }
        await this.setPatient(appt.patient_id[0]);
    }

    changePatient() {
        if (this.state.opd) {
            // The visit already exists for this patient; changing means a new consultation.
            this.resetForm();
        }
        this.state.patient = null;
        this.state.history = [];
        this.state.patientVisits = [];
        this.state.appointment = null;
    }

    priorityLabel(priority) {
        return priority === "2" ? _t("Emergency") : _t("Urgent");
    }

    get noDiagnosisLabel() {
        return _t("No diagnosis recorded");
    }

    /** Up to two initials, shown when the patient has no photo. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    /** Small rendition of the patient photo (only used when one exists). */
    avatarUrl(patient) {
        return `/web/image/hospital.patient/${patient.id}/image_1920/96x96`;
    }

    /** Whether a charting step has anything in it - drives its step circle. */
    stepDone(step) {
        const f = this.state.form;
        switch (step) {
            case "patient":
                return !!this.state.patient;
            case "vitals":
                return VITALS.some(([field]) => f[field] !== "" && f[field] !== null && f[field] !== undefined);
            case "assessment":
                return ASSESSMENT.some(([field]) => (f[field] || "").trim());
            case "medicines":
                return this.state.lines.length > 0;
            case "followup":
                return !!(f.follow_up_date || (f.notes || "").trim());
        }
        return false;
    }

    /** "43 yrs · Male · 0497 2727282" - for places that show the reference separately. */
    patientDetails(p) {
        return [p.age ? _t("%s yrs", p.age) : "", GENDER_LABEL[p.gender] || "", p.phone || ""].filter(Boolean).join(" · ");
    }

    patientMeta(p) {
        return [p.patient_ref, p.age ? _t("%s yrs", p.age) : "", GENDER_LABEL[p.gender] || ""].filter(Boolean).join(" · ");
    }

    queueTime(appt) {
        return appt.appointment_time ? formatFloatTime(appt.appointment_time) : "";
    }

    isActiveAppointment(appt) {
        return (this.state.appointment && this.state.appointment.id === appt.id)
            || (this.state.opd && appt.opd_id && appt.opd_id[0] === this.state.opd.id);
    }

    formatDate(raw) {
        if (!raw) return "";
        const [y, m, d] = String(raw).split("-").map(Number);
        return formatLocalDate(new Date(y, m - 1, d), { day: "numeric", month: "short", year: "numeric" });
    }

    // ── Clinical fields ───────────────────────────────────────────────── //

    get ready() {
        return !!(this.state.patient && this.state.doctorId);
    }

    onFieldInput(field, ev) {
        this.state.form[field] = ev.target.value;
    }

    get bmi() {
        const weight = parseFloat(this.state.form.weight);
        const height = parseFloat(this.state.form.height) / 100;
        return weight > 0 && height > 0 ? (weight / (height * height)).toFixed(1) : "";
    }

    onPrescriptionNotesInput(ev) {
        this.state.prescriptionNotes = ev.target.value;
    }

    // ── Medicines ─────────────────────────────────────────────────────── //

    onMedInput(ev) {
        this.state.medQuery = ev.target.value;
        this.debouncedMedSearch();
    }

    async searchMedicines() {
        const q = this.state.medQuery.trim();
        if (!q) {
            this.state.medResults = [];
            return;
        }
        this.state.medSearching = true;
        try {
            this.state.medResults = await this.orm.searchRead(
                "product.product",
                [["type", "=", "consu"], "|", ["name", "ilike", q], ["default_code", "ilike", q]],
                ["display_name"],
                { limit: 8, order: "name" }
            );
        } finally {
            this.state.medSearching = false;
        }
    }

    addMedicine(product) {
        this.state.lines.push({
            key: ++lineKey,
            product_id: product.id,
            product_name: product.display_name,
            quantity: 1,
            dosage: "",
            frequency: "once",
            duration_days: "",
            route: "oral",
            instructions: "",
        });
        this.state.medQuery = "";
        this.state.medResults = [];
    }

    removeLine(line) {
        const index = this.state.lines.findIndex((l) => l.key === line.key);
        if (index >= 0) this.state.lines.splice(index, 1);
    }

    onLineInput(line, field, ev) {
        line[field] = ev.target.value;
    }

    frequencyLabel(value) {
        return (FREQUENCIES.find(([v]) => v === value) || [, ""])[1];
    }

    routeLabel(value) {
        return (ROUTES.find(([v]) => v === value) || [, ""])[1];
    }

    /** "1 × 500 mg · Twice daily · 5 days · Oral" for the preview. */
    lineSummary(line) {
        const parts = [];
        const qty = parseFloat(line.quantity);
        parts.push(line.dosage ? `${qty || 1} × ${line.dosage}` : _t("Qty %s", qty || 1));
        parts.push(this.frequencyLabel(line.frequency));
        const days = parseInt(line.duration_days);
        if (days > 0) parts.push(days === 1 ? _t("1 day") : _t("%s days", days));
        parts.push(this.routeLabel(line.route));
        return parts.filter(Boolean).join(" · ");
    }

    // ── Preview ───────────────────────────────────────────────────────── //

    get todayLabel() {
        return formatLocalDate(new Date(), { day: "numeric", month: "long", year: "numeric" });
    }

    get vitalsSummary() {
        const f = this.state.form;
        const parts = [];
        if (f.blood_pressure_systolic && f.blood_pressure_diastolic) {
            parts.push(`BP ${f.blood_pressure_systolic}/${f.blood_pressure_diastolic}`);
        }
        if (f.pulse_rate) parts.push(`${_t("Pulse")} ${f.pulse_rate}`);
        if (f.temperature) parts.push(`${f.temperature} °C`);
        if (f.oxygen_saturation) parts.push(`SpO₂ ${f.oxygen_saturation}%`);
        if (this.bmi) parts.push(`BMI ${this.bmi}`);
        return parts.join(" · ");
    }

    get hasPrescription() {
        return this.state.lines.length > 0;
    }

    // ── Saving ────────────────────────────────────────────────────────── //

    buildPayload() {
        const f = this.state.form;
        const payload = {
            id: this.state.opd ? this.state.opd.id : false,
            patient_id: this.state.patient.id,
            doctor_id: this.state.doctorId,
            appointment_id: this.state.appointment ? this.state.appointment.id : false,
            follow_up_date: f.follow_up_date || false,
            notes: f.notes || false,
            prescription_notes: this.state.prescriptionNotes || false,
            lines: this.state.lines.map((line) => ({
                product_id: line.product_id,
                quantity: parseFloat(line.quantity) || 1,
                dosage: line.dosage || false,
                frequency: line.frequency,
                duration_days: parseInt(line.duration_days) || 0,
                route: line.route,
                instructions: line.instructions || false,
            })),
        };
        for (const [field] of ASSESSMENT) payload[field] = f[field] || false;
        for (const [field, , , step] of VITALS) {
            const value = step === "1" ? parseInt(f[field]) : parseFloat(f[field]);
            payload[field] = Number.isFinite(value) ? value : 0;
        }
        return payload;
    }

    async save(complete) {
        if (!this.ready || this.state.saving) return;
        this.state.saving = true;
        try {
            const result = await this.orm.call("hospital.opd", "save_consultation", [this.buildPayload()], { complete });
            this.state.lastSaved = { ...result, completed: complete, patientName: this.state.patient.name };
            if (complete) {
                this.notification.add(_t("Consultation %s completed.", result.name), { type: "success" });
                this.resetForm();
                this.state.patient = null;
                this.state.history = [];
                this.state.patientVisits = [];
            } else {
                this.state.opd = { id: result.id, name: result.name, state: result.state };
                if (!this.state.patientVisits.some((v) => v.id === result.id)) {
                    this.state.patientVisits.unshift({
                        id: result.id, name: result.name, state: result.state, date: todayStr(), doctor_id: [this.state.doctorId, this.doctorName],
                    });
                }
                this.notification.add(_t("Consultation %s saved.", result.name), { type: "success" });
            }
            await this.loadQueue();
        } catch (err) {
            this.notification.add(err.data?.message || err.message || _t("The consultation could not be saved."), {
                type: "danger",
            });
        } finally {
            this.state.saving = false;
        }
    }

    resetForm() {
        this.state.opd = null;
        this.state.appointment = null;
        this.state.form = emptyForm();
        this.state.lines = [];
        this.state.prescriptionNotes = "";
        this.state.medQuery = "";
        this.state.medResults = [];
        this.state.referralSuccessMsg = "";
        this.state.showReferralModal = false;
        // A fresh chart starts at Vitals, not wherever the last one ended.
        const chart = this.chartRef();
        if (chart) {
            chart.scrollTop = 0;
        }
    }

    dismissSaved() {
        this.state.lastSaved = null;
    }

    startOver() {
        this.resetForm();
        this.state.patient = null;
        this.state.history = [];
        this.state.patientVisits = [];
        this.state.lastSaved = null;
        this.state.referralSuccessMsg = "";
    }

    // ── Referrals ─────────────────────────────────────────────────────── //

    async openReferralModal() {
        if (!this.state.patient) {
            this.notification.add(_t("Please pick a patient before creating a referral."), { type: "warning" });
            return;
        }
        if (!this.state.allSpecializations.length) {
            this.state.allSpecializations = await this.orm.searchRead(
                "hospital.specialization",
                [["active", "=", true]],
                ["id", "name"],
                { order: "name" }
            );
        }
        const initialReason = (this.state.form.diagnosis || this.state.form.treatment_plan || "").trim();
        const firstSpecId = this.state.allSpecializations.length ? this.state.allSpecializations[0].id : null;
        this.state.referralForm = {
            specializationId: firstSpecId,
            doctorId: null,
            priority: "0",
            reason: initialReason,
        };
        await this._updateReferralDoctors();
        this.state.showReferralModal = true;
    }

    closeReferralModal() {
        this.state.showReferralModal = false;
        this.state.referralSaving = false;
    }

    async onReferralSpecializationChange(ev) {
        const specId = parseInt(ev.target.value, 10) || null;
        this.state.referralForm.specializationId = specId;
        this.state.referralForm.doctorId = null;
        await this._updateReferralDoctors();
    }

    onReferralDoctorChange(ev) {
        this.state.referralForm.doctorId = parseInt(ev.target.value, 10) || null;
    }

    onReferralPriorityChange(ev) {
        this.state.referralForm.priority = ev.target.value;
    }

    onReferralReasonChange(ev) {
        this.state.referralForm.reason = ev.target.value;
    }

    async _updateReferralDoctors() {
        const domain = [["hospital_role", "=", "doctor"], ["active", "=", true]];
        if (this.state.referralForm.specializationId) {
            domain.push(["specialization_ids", "in", [this.state.referralForm.specializationId]]);
        }
        this.state.referralDoctors = await this.orm.searchRead(
            "hr.employee",
            domain,
            ["id", "name"],
            { order: "name" }
        );
    }

    get selectedReferralSpecName() {
        const s = this.state.allSpecializations.find((sp) => sp.id === this.state.referralForm.specializationId);
        return s ? s.name : _t("specialization");
    }

    async submitReferral() {
        if (!this.state.referralForm.specializationId) {
            this.notification.add(_t("Please select a target specialization."), { type: "warning" });
            return;
        }
        if (!this.state.referralForm.reason || !this.state.referralForm.reason.trim()) {
            this.notification.add(_t("Please provide a reason / clinical indication for the referral."), { type: "warning" });
            return;
        }
        this.state.referralSaving = true;
        try {
            if (!this.state.opd?.id) {
                await this.save(false);
            }
            await this.orm.create("hospital.patient.referral", [{
                patient_id: this.state.patient.id,
                referring_doctor_id: this.state.doctorId,
                source_opd_id: this.state.opd?.id || false,
                specialization_id: this.state.referralForm.specializationId,
                doctor_id: this.state.referralForm.doctorId || false,
                priority: this.state.referralForm.priority || "0",
                reason: this.state.referralForm.reason.trim(),
            }]);
            this.state.showReferralModal = false;
            const specName = this.selectedReferralSpecName;
            this.notification.add(_t("Patient successfully referred to %s.", specName), {
                type: "success",
            });
            this.state.referralSuccessMsg = _t("Referred to %s", specName);
        } catch (err) {
            this.notification.add(err.message || _t("Failed to create referral."), { type: "danger" });
        } finally {
            this.state.referralSaving = false;
        }
    }

    openRecord(model, id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("medico_hospital_management.Consultation", Consultation);
