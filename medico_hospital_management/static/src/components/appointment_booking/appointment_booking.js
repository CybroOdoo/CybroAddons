/** @odoo-module **/

import { Component, onMounted, onPatched, onWillStart, onWillUnmount, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { formatCurrency } from "@web/core/currency";
import { user } from "@web/core/user";
import { formatLocalDate } from "../hospital_dashboard/dashboard_common";

/** A handful of confetti-piece configs for the post-booking celebration - a
 * plain function (not a getter) since it's only ever called once, right
 * before `state.success` flips true, and its output never needs to change
 * again while the success screen is showing. */
function buildConfetti() {
    const colors = ["#1A7A5E", "#2563EB", "#D97706", "#E11D48", "#7C3AED", "#16A34A"];
    return Array.from({ length: 26 }, (_, i) => ({
        left: Math.random() * 100,
        color: colors[i % colors.length],
        delay: Math.random() * 0.35,
        duration: 1.1 + Math.random() * 0.7,
        rotate: Math.round(Math.random() * 360),
        drift: Math.round((Math.random() - 0.5) * 70),
    }));
}

/**
 * A slot's clock label, e.g. 9.5 -> "09:30". Slots follow each doctor's
 * Working Schedule, so they are not always on the half hour.
 * @param {number} value float hour
 * @returns {string}
 */
function slotLabel(value) {
    const h = Math.floor(value);
    const m = Math.round((value - h) * 60);
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

/** @returns {string} local YYYY-MM-DD, avoids the UTC-shift bug of toISOString() */
function formatDateISO(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function todayISO() {
    return formatDateISO(new Date());
}

/** Current local time as a slot value (9.5 = 09:30), to rule out past slots today. */
function nowHour() {
    const d = new Date();
    return d.getHours() + d.getMinutes() / 60;
}

/** Days offered in the schedule strip (today + 6). */
const BOOKING_DAYS = 7;

/** Side of the square patient photo taken from the webcam (px). */
const PHOTO_SIZE = 512;


/** @type {{ value: string, label: string, icon: string, desc: string }[]} */
const APPOINTMENT_TYPES = [
    { value: "opd", label: _t("OPD Consultation"), icon: "stethoscope", desc: _t("Outpatient visit") },
    { value: "followup", label: _t("Follow-up"), icon: "event_available", desc: _t("Review of an earlier visit") },
    { value: "referral", label: _t("Referral"), icon: "sync_alt", desc: _t("Referred consultation") },
    { value: "emergency", label: _t("Emergency"), icon: "emergency", desc: _t("Urgent, seen first") },
    { value: "procedure", label: _t("Procedure"), icon: "medical_services", desc: _t("Planned intervention") },
];

/**
 * "Book Appointment" client action - a single-screen booking canvas.
 *
 * Everything needed to create a `hospital.appointment` (and optionally a new
 * `hospital.patient`) is on one page, always mounted, in reading order:
 *   Patient -> Visit type -> Doctor -> Schedule -> Notes,
 * with a sticky "appointment ticket" alongside that fills in live and holds
 * the Book button. Sections whose prerequisite is unmet (e.g. the schedule
 * before a doctor is chosen) are dimmed and disabled rather than hidden, so
 * the whole workflow stays visible and orientation is never lost.
 * Picking a doctor/date eagerly (re)loads the relevant ORM data (month
 * bookings, day's booked slots) so availability is never stale.
 */
export class AppointmentBooking extends Component {
    static template = "medico_hospital_management.AppointmentBooking";
    // Registered as an ir.actions.client tag below, so the action framework
    // always injects action/actionId/updateActionState/className — declaring
    // an exact-empty schema here would reject those as "unknown key" under
    // Owl's dev-mode prop validation (e.g. when loaded with ?debug=assets).
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    /**
     * Initializes services, static lookup data, and the reactive wizard
     * state, then kicks off the initial specialization/doctor load so step 2
     * is ready to render the moment the user reaches it.
     */
    setup() {
        /** @type {import("@web/core/orm_service").ORM} */
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.APPOINTMENT_TYPES = APPOINTMENT_TYPES;

        this.state = proxy({
            saving: false,
            success: false,          // post-booking celebration screen

            // ── Patient ───────────────────────────────────────────────── //
            patientQuery: "",
            patientResults: [],
            patientSearching: false,
            selectedPatient: null,
            showNewForm: false,
            newPatient: { name: "", gender: "male", phone: "", photo: "" },   // photo: data URL
            camera: { active: false, starting: false, error: "" },
            appointmentType: "opd",
            recentPatients: [],      // quick-pick: last few patients booked for
            pendingReferrals: [],
            selectedReferralId: null,
            showReferralPopup: false,

            // ── Doctor ────────────────────────────────────────────────── //
            specializations: [],
            activeSpec: null,          // selected specialization filter id
            doctors: [],
            selectedDoctor: null,
            doctorQuery: "",          // free-text filter over the loaded doctors
            weekBookings: {},         // { doctorId: { 'YYYY-MM-DD': [times] } } for BOOKING_DAYS

            // ── Date & Time ───────────────────────────────────────────── //
            date: "",
            time: null,                // float (8.0, 8.5, …)
            bookedSlots: [],
            slotPatients: {},          // { time: patientName } for booked slots
            // { doctorId: { 'YYYY-MM-DD': [floatHour, ...] } } from each
            // doctor's Working Schedule - what they can be booked at.
            schedule: {},

            // ── Notes ─────────────────────────────────────────────────── //
            chiefComplaint: "",
        });

        // Not reactive on purpose: generated once right before `state.success`
        // flips true, and never changes while the success screen is up, so
        // there's nothing here for Owl's reactivity to usefully track.
        this.confettiPieces = [];

        onWillStart(async () => {
            await this._loadSpecializations();
            await Promise.all([this._loadDoctors(), this._loadRecentPatients()]);
        });

        // Small power-user shortcuts: Enter books (once complete), Escape cancels
        // - both skipped while focus is on a natively-interactive element
        // (typing in the patient search box, an <input>/<textarea>/<select>,
        // or a real <button>) so they only fire as a convenience, never as a
        // surprise mid-typing or as a double-fire on top of a button's own
        // native Enter-triggers-click behavior.
        this._onKeydown = (ev) => this._handleKeydown(ev);
        onMounted(() => browser.addEventListener("keydown", this._onKeydown));
        onWillUnmount(() => browser.removeEventListener("keydown", this._onKeydown));

        // Webcam for the new patient's photo. The <video> only exists once
        // the camera is active, so the stream is attached after that render.
        this.videoRef = signal.ref();
        this.cameraStream = null;
        onPatched(() => {
            const video = this.videoRef();
            if (video && this.cameraStream && video.srcObject !== this.cameraStream) {
                video.srcObject = this.cameraStream;
            }
        });
        onWillUnmount(() => this.stopCamera());
    }

    // ────────────────────────────────────────────────────────────────────────
    // Getters
    // ────────────────────────────────────────────────────────────────────────

    /** Patient part complete: an existing patient chosen, or a valid new one. */
    get patientDone() {
        return this.state.showNewForm
            ? !!(this.state.newPatient.name.trim() && this.state.newPatient.gender)
            : !!this.state.selectedPatient;
    }

    get doctorDone() {
        return !!this.state.selectedDoctor;
    }

    get scheduleDone() {
        return !!(this.state.date && this.state.time !== null);
    }

    /** Everything required to create the appointment is in place. */
    get canBook() {
        return this.patientDone && this.doctorDone && this.scheduleDone;
    }

    /** Checklist for the ticket: [{ key, label, done }] in reading order. */
    get checklist() {
        return [
            { key: "patient", label: _t("Patient"), done: this.patientDone },
            { key: "type", label: _t("Visit type"), done: !!this.state.appointmentType },
            { key: "doctor", label: _t("Doctor"), done: this.doctorDone },
            { key: "schedule", label: _t("Date & time"), done: this.scheduleDone },
        ];
    }

    get detailsProgressLabel() {
        return _t("%(done)s of %(total)s details added", {
            done: this.completedCount,
            total: this.checklist.length,
        });
    }

    get bookingConfirmedLabel() {
        return _t("%(patient)s is booked with %(doctor)s on %(date)s at %(time)s.", {
            patient: this.patientDisplayName,
            doctor: this.state.selectedDoctor ? this.state.selectedDoctor.name : "",
            date: this.formattedSelectedDate,
            time: this.formattedTime,
        });
    }

    get completedCount() {
        return this.checklist.filter((c) => c.done).length;
    }

    /** @returns {string} what is still missing - drives the ticket's hint under the Book button. */
    get bookHint() {
        const missing = this.checklist.filter((c) => !c.done).map((c) => c.label.toLowerCase());
        if (!missing.length) return "";
        if (missing.length === 1) return _t("Add the %s to book.", missing[0]);
        return _t("Still needed: %s and %s.", missing.slice(0, -1).join(", "), missing[missing.length - 1]);
    }

    /** Doctors matching the card's search box (name, specialization, qualification). */
    get filteredDoctors() {
        const q = this.state.doctorQuery.trim().toLowerCase();
        if (!q) return this.state.doctors;
        return this.state.doctors.filter((d) => {
            const hay = `${d.name} ${d.qualification || ""} ${this.doctorSpecs(d).join(" ")}`.toLowerCase();
            return hay.includes(q);
        });
    }

    /**
     * Doctors shown inline on the card: a fixed-size preview so the card's
     * height never changes (the full list lives in the picker dialog). The
     * selected doctor is always included, even if it falls outside the preview.
     */
    onDoctorSearch(ev) {
        this.state.doctorQuery = ev.target.value;
    }

    /** Specializations (or qualification) of the chosen doctor, for its summary row. */
    get selectedDoctorSubtitle() {
        const doc = this.state.selectedDoctor;
        return doc ? this.doctorSpecs(doc).join(", ") || doc.qualification || "" : "";
    }

    clearDate() {
        this.state.date = "";
        this.state.time = null;
        this.state.bookedSlots = [];
        this.state.slotPatients = {};
    }

    get selectedTypeMeta() {
        return APPOINTMENT_TYPES.find(t => t.value === this.state.appointmentType);
    }

    /**
     * The selected doctor's scheduled slots for the selected day; booked
     * ones and (today) past ones are taken. An empty list means the doctor
     * is not working that day at all, which the pane says in words.
     */
    get availableSlots() {
        const isToday = this.state.date === todayISO();
        const now = nowHour();
        const doctorId = this.state.selectedDoctor?.id;
        if (!doctorId) {
            return [];
        }
        return this._scheduledSlots(doctorId, this.state.date).map((value) => ({
            value,
            label: slotLabel(value),
            past: isToday && value <= now,
            taken: this.state.bookedSlots.includes(value) || (isToday && value <= now),
        }));
    }

    /** Whether the chosen doctor works at all on the chosen day. */
    get doctorWorksToday() {
        const doctorId = this.state.selectedDoctor?.id;
        return !!doctorId && this._scheduledSlots(doctorId, this.state.date).length > 0;
    }

    /** availableSlots split into the Morning / Afternoon rows. */
    get slotGroups() {
        const slots = this.availableSlots;
        return [
            { key: "morning", label: _t("Morning"), slots: slots.filter((s) => s.value < 12) },
            { key: "afternoon", label: _t("Afternoon"), slots: slots.filter((s) => s.value >= 12) },
        ].filter((g) => g.slots.length);
    }

    // ────────────────────────────────────────────────────────────────────────
    // Week availability (doctor list "next free" and the 7-day strip)
    // ────────────────────────────────────────────────────────────────────────

    /** The doctor's Working Schedule for a day, as float hours. */
    _scheduledSlots(doctorId, dateStr) {
        if (!doctorId || !dateStr) {
            return [];
        }
        return (this.state.schedule[doctorId] || {})[dateStr] || [];
    }

    /** Free slots of `doctorId` on `dateStr`: scheduled, minus the loaded
     *  week's bookings, minus what has already passed today. */
    _freeSlots(doctorId, dateStr) {
        const booked = (this.state.weekBookings[doctorId] || {})[dateStr] || [];
        const now = dateStr === todayISO() ? nowHour() : -1;
        return this._scheduledSlots(doctorId, dateStr)
            .filter((value) => value > now && !booked.includes(value))
            .map((value) => ({ value, label: slotLabel(value) }));
    }

    /** The next BOOKING_DAYS days, with the selected doctor's free-slot count. */
    get weekDays() {
        const doctorId = this.state.selectedDoctor?.id;
        const days = [];
        for (let i = 0; i < BOOKING_DAYS; i++) {
            const d = new Date();
            d.setDate(d.getDate() + i);
            const dateStr = formatDateISO(d);
            days.push({
                dateStr,
                isToday: i === 0,
                weekday: i === 0 ? _t("Today") : formatLocalDate(d, { weekday: "short" }),
                day: d.getDate(),
                free: doctorId ? this._freeSlots(doctorId, dateStr).length : null,
                // A day with no scheduled slots is a day off, not a full
                // one - the strip says which.
                scheduled: doctorId ? this._scheduledSlots(doctorId, dateStr).length : null,
                isSelected: this.state.date === dateStr,
            });
        }
        return days;
    }

    /** "Next today 10:00" / "Next Fri 09:30" for a doctor row. */
    nextFreeLabel(doctor) {
        for (const day of this.weekDays) {
            const [slot] = this._freeSlots(doctor.id, day.dateStr);
            if (slot) {
                const when = day.isToday ? _t("today") : day.weekday;
                return _t("Next %(when)s %(time)s", { when, time: slot.label });
            }
        }
        return _t("Fully booked this week");
    }

    get formattedTime() {
        const t = this.state.time;
        if (t === null) return "—";
        const h = Math.floor(t);
        const m = Math.round((t % 1) * 60);
        return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    }

    get formattedSelectedDate() {
        if (!this.state.date) return "";
        const [y, m, d] = this.state.date.split("-").map(Number);
        return formatLocalDate(new Date(y, m - 1, d), {
            weekday: "short", month: "short", day: "numeric",
        });
    }

    slotTitle(slot) {
        if (slot.past) return _t("Already passed");
        return slot.taken ? _t("Booked - %s", this.state.slotPatients[slot.value] || "") : "";
    }

    /** Two-letter initials for avatar chips (patients and doctors). */
    initials(name) {
        return String(name || "").replace(/^Dr\.?\s+/i, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";
    }

    genderLabel(g) {
        return { male: _t("Male"), female: _t("Female"), other: _t("Other") }[g] || "";
    }

    /** Names of a doctor's specializations, resolved from the loaded list. */
    doctorSpecs(doc) {
        const byId = Object.fromEntries(this.state.specializations.map((sp) => [sp.id, sp.name]));
        return (doc.specialization_ids || []).map((id) => byId[id]).filter(Boolean);
    }

    fee(amount) {
        return amount ? formatCurrency(amount, user.activeCompany.currency_id) : "";
    }

    setNewPatientGender(gender) {
        this.state.newPatient = { ...this.state.newPatient, gender };
    }

    onChiefComplaintInput(ev) {
        this.state.chiefComplaint = ev.target.value;
    }

    get patientDisplayName() {
        if (this.state.selectedPatient) return this.state.selectedPatient.name;
        if (this.state.showNewForm && this.state.newPatient.name) return _t("%s (new)", this.state.newPatient.name);
        return "—";
    }

    // ────────────────────────────────────────────────────────────────────────
    // Data loading
    // ────────────────────────────────────────────────────────────────────────

    async _loadSpecializations() {
        this.state.specializations = await this.orm.searchRead(
            "hospital.specialization",
            [["active", "=", true]],
            ["id", "name"],
            { order: "name" }
        );
    }

    async _loadDoctors() {
        const domain = [["active", "=", true], ["hospital_role", "=", "doctor"]];
        if (this.state.activeSpec) {
            domain.push(["specialization_ids", "in", [this.state.activeSpec]]);
        }
        this.state.doctors = await this.orm.searchRead(
            "hr.employee",
            domain,
            ["id", "name", "specialization_ids", "qualification", "consultation_fee", "experience_years"],
            { order: "name" }
        );
        await this._loadWeekBookings();
    }

    /**
     * Booked slots of every listed doctor for the next BOOKING_DAYS days, in
     * one read: drives each doctor row's "next free" and the day strip's
     * free counts. The selected day's own slots are re-read on selection
     * (_loadBookedSlots), so a slot taken meanwhile still shows as booked.
     */
    async _loadWeekBookings() {
        const ids = this.state.doctors.map((d) => d.id);
        if (!ids.length) {
            this.state.weekBookings = {};
            this.state.schedule = {};
            return;
        }
        const last = new Date();
        last.setDate(last.getDate() + BOOKING_DAYS - 1);
        await this._loadSchedule(ids, todayISO(), formatDateISO(last));
        const rows = await this.orm.searchRead(
            "hospital.appointment",
            [
                ["doctor_id", "in", ids],
                ["appointment_date", ">=", todayISO()],
                ["appointment_date", "<=", formatDateISO(last)],
                ["state", "!=", "cancelled"],
            ],
            ["doctor_id", "appointment_date", "appointment_time"]
        );
        const map = {};
        for (const r of rows) {
            const byDay = map[r.doctor_id[0]] || (map[r.doctor_id[0]] = {});
            (byDay[r.appointment_date] || (byDay[r.appointment_date] = [])).push(r.appointment_time);
        }
        this.state.weekBookings = map;
    }

    /**
     * Each listed doctor's bookable times for the whole strip, from their
     * Working Schedule (resource.calendar) - see
     * hr.employee.get_hospital_booking_slots. One call for every doctor and
     * day on screen, so the strip's free counts, the "next free" labels and
     * the slot rows all read the same schedule.
     */
    async _loadSchedule(doctorIds, dateFrom, dateTo) {
        try {
            this.state.schedule = await this.orm.call(
                "hr.employee", "get_hospital_booking_slots", [doctorIds, dateFrom, dateTo]
            );
        } catch (err) {
            // Without a schedule nothing is bookable, which would be a
            // silent dead end - say so and leave the strip empty.
            this.state.schedule = {};
            this.notification.add(
                err.message || _t("Could not read the doctors' working schedules."),
                { type: "danger" }
            );
        }
    }

    /** Quick-pick list of the last few distinct patients booked for, newest first. */
    async _loadRecentPatients() {
        const recent = await this.orm.searchRead(
            "hospital.appointment",
            [],
            ["patient_id"],
            { order: "create_date desc", limit: 25 }
        );
        const ids = [];
        const seen = new Set();
        for (const a of recent) {
            if (!a.patient_id || seen.has(a.patient_id[0])) continue;
            seen.add(a.patient_id[0]);
            ids.push(a.patient_id[0]);
            if (ids.length >= 5) break;
        }
        this.state.recentPatients = ids.length
            ? await this.orm.read("hospital.patient", ids, ["id", "name", "patient_ref", "age", "gender", "phone"])
            : [];
    }

    /**
     * Loads the selected doctor's booked slots for the selected date, so
     * `availableSlots` can mark them as taken and block double-booking.
     */
    async _loadBookedSlots() {
        if (!this.state.selectedDoctor || !this.state.date) return;
        const booked = await this.orm.searchRead(
            "hospital.appointment",
            [
                ["doctor_id", "=", this.state.selectedDoctor.id],
                ["appointment_date", "=", this.state.date],
                // Cancelled appointments free up their slot again.
                ["state", "not in", ["cancelled"]],
            ],
            ["appointment_time", "patient_id"]
        );
        this.state.bookedSlots = booked.map(b => b.appointment_time);
        this.state.slotPatients = Object.fromEntries(
            booked.map(b => [b.appointment_time, b.patient_id ? b.patient_id[1] : ""])
        );
    }

    // ────────────────────────────────────────────────────────────────────────
    // Step 1 — Patient
    // ────────────────────────────────────────────────────────────────────────

    /**
     * Live-searches patients by name/reference/phone as the user types -
     * fires on every keystroke, including the very first letter.
     * @param {InputEvent} ev
     */
    async onPatientSearch(ev) {
        const q = ev.target.value;
        this.state.patientQuery = q;
        if (!q) {
            // Nothing typed - nothing to search.
            this.state.patientResults = [];
            return;
        }
        this.state.patientSearching = true;
        try {
            const cleanQ = q.trim().toLowerCase();
            // Prefix-match on name ("a" -> names starting with A).
            // For patient_ref: only search reference if query contains digits (e.g. "00042", "42")
            // or explicitly starts with "pat", preventing single letters like 'p', 'a', or 't'
            // from matching the static "PAT/" prefix on every single patient in the database.
            const domain = [
                "|",
                ["name", "=ilike", q + "%"],
                ["phone", "ilike", q],
            ];
            if (/\d/.test(cleanQ) || cleanQ.startsWith("pat")) {
                domain.unshift("|");
                domain.push(["patient_ref", "ilike", q]);
            }
            this.state.patientResults = await this.orm.searchRead(
                "hospital.patient",
                domain,
                ["id", "name", "patient_ref", "age", "gender", "phone", "street", "city"],
                { limit: 8, order: "name" }
            );
        } finally {
            this.state.patientSearching = false;
        }
    }

    /** Picking keeps the list (search results or recents) in view, highlighted. */
    async selectPatient(patient) {
        this.state.selectedPatient = patient;
        this.state.showNewForm = false;
        this.state.selectedReferralId = null;
        await this._loadPatientReferrals(patient.id);
        if (this.state.pendingReferrals.length > 0) {
            this.state.showReferralPopup = true;
        }
    }

    async _loadPatientReferrals(patientId) {
        if (!patientId) {
            this.state.pendingReferrals = [];
            return;
        }
        try {
            this.state.pendingReferrals = await this.orm.searchRead(
                "hospital.patient.referral",
                [["patient_id", "=", patientId], ["state", "=", "pending"]],
                ["id", "name", "referral_date", "specialization_id", "department_id", "doctor_id", "referring_doctor_id", "priority", "reason"],
                { order: "priority desc, referral_date desc" }
            );
        } catch {
            this.state.pendingReferrals = [];
        }
    }

    get selectedReferral() {
        if (!this.state.selectedReferralId) return null;
        return this.state.pendingReferrals.find((r) => r.id === this.state.selectedReferralId) || null;
    }

    openReferralPopup() {
        if (!this.state.selectedPatient) {
            this.notification.add(_t("Please select a patient first."), { type: "warning" });
            return;
        }
        if (!this.state.pendingReferrals.length) {
            this.notification.add(_t("This patient has no pending referrals."), { type: "info" });
            return;
        }
        this.state.showReferralPopup = true;
    }

    closeReferralPopup() {
        this.state.showReferralPopup = false;
    }

    async applyReferral(ref) {
        this.state.selectedReferralId = ref.id;
        this.state.appointmentType = "referral";
        this.state.chiefComplaint = ref.reason || "";
        if (ref.specialization_id) {
            await this.filterSpecialization(ref.specialization_id[0]);
        }
        if (ref.doctor_id) {
            const targetDoc = this.state.doctors.find((d) => d.id === ref.doctor_id[0]);
            if (targetDoc) {
                this.selectDoctor(targetDoc);
            }
        }
        this.notification.add(_t("Referral '%s' applied to booking.", ref.name), { type: "info" });
    }

    async applyReferralAndClose(ref) {
        await this.applyReferral(ref);
        this.state.showReferralPopup = false;
    }

    clearReferral() {
        this.state.selectedReferralId = null;
        if (this.state.appointmentType === "referral") {
            this.state.appointmentType = "opd";
        }
        this.state.chiefComplaint = "";
        this.notification.add(_t("Referral unlinked from appointment."), { type: "info" });
    }

    dismissReferral() {
        this.clearReferral();
    }

    /** The list shown under the search: results while searching, else recents
     * - with the chosen patient kept on top if it isn't in that list. */
    get patientRows() {
        const rows = this.state.patientQuery.trim() ? this.state.patientResults : this.state.recentPatients;
        const sel = this.state.selectedPatient;
        return sel && !rows.some((r) => r.id === sel.id) ? [sel, ...rows] : rows;
    }

    /** "71 yrs · Male · 0497 2645987" for rows and the ticket. */
    patientMeta(p) {
        return [p.age ? _t("%s yrs", p.age) : "", p.gender ? this.genderLabel(p.gender) : "", p.phone || ""]
            .filter(Boolean).join(" · ");
    }

    toggleNewForm() {
        this.state.showNewForm = !this.state.showNewForm;
        if (!this.state.showNewForm) {
            this.stopCamera();
        }
        if (this.state.showNewForm) {
            this.state.selectedPatient = null;
            this.state.patientQuery = "";
            this.state.patientResults = [];
            this.state.pendingReferrals = [];
            this.state.selectedReferralId = null;
        }
    }

    // ────────────────────────────────────────────────────────────────────────
    // New patient photo (webcam or file)
    // ────────────────────────────────────────────────────────────────────────

    async startCamera() {
        const camera = this.state.camera;
        camera.error = "";
        if (!browser.navigator.mediaDevices?.getUserMedia) {
            // Browsers only expose the camera on secure pages (HTTPS or localhost).
            camera.error = _t("The camera isn't available here. Open Odoo over HTTPS (or on localhost), or upload a photo instead.");
            return;
        }
        camera.starting = true;
        try {
            this.cameraStream = await browser.navigator.mediaDevices.getUserMedia({
                video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
                audio: false,
            });
            camera.active = true;
        } catch (err) {
            camera.error = err?.name === "NotAllowedError"
                ? _t("Camera access was blocked. Allow it in the browser's site settings, or upload a photo instead.")
                : err?.name === "NotFoundError"
                    ? _t("No camera was found on this device. Upload a photo instead.")
                    : _t("The camera could not be started (%s).", err?.message || err?.name || "");
        } finally {
            camera.starting = false;
        }
    }

    stopCamera() {
        for (const track of this.cameraStream?.getTracks() || []) {
            track.stop();
        }
        this.cameraStream = null;
        this.state.camera.active = false;
    }

    /** Grabs the current frame as a centred square JPEG, then turns the camera off. */
    capturePhoto() {
        const video = this.videoRef();
        if (!video || !video.videoWidth) return;
        const side = Math.min(video.videoWidth, video.videoHeight);
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = PHOTO_SIZE;
        const ctx = canvas.getContext("2d");
        // The preview is mirrored (selfie view); keep the saved photo the same.
        ctx.translate(PHOTO_SIZE, 0);
        ctx.scale(-1, 1);
        ctx.drawImage(
            video,
            (video.videoWidth - side) / 2, (video.videoHeight - side) / 2, side, side,
            0, 0, PHOTO_SIZE, PHOTO_SIZE
        );
        this.state.newPatient = { ...this.state.newPatient, photo: canvas.toDataURL("image/jpeg", 0.9) };
        this.stopCamera();
    }

    onPhotoFile(ev) {
        const file = ev.target.files && ev.target.files[0];
        ev.target.value = "";   // picking the same file again still fires change
        if (!file) return;
        if (!file.type.startsWith("image/")) {
            this.state.camera.error = _t("Choose an image file (JPEG or PNG).");
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            this.state.camera.error = "";
            this.state.newPatient = { ...this.state.newPatient, photo: reader.result };
        };
        reader.readAsDataURL(file);
    }

    removePhoto() {
        this.state.newPatient = { ...this.state.newPatient, photo: "" };
    }

    onNewPatientField(field, ev) {
        this.state.newPatient = { ...this.state.newPatient, [field]: ev.target.value };
    }

    setAppointmentType(type) {
        this.state.appointmentType = type;
        if (type === "referral") {
            if (this.state.pendingReferrals.length > 0) {
                this.state.showReferralPopup = true;
            } else if (this.state.selectedPatient) {
                this.notification.add(
                    _t("This patient has no pending referrals. You can create a referral during an OPD consultation or select another visit type."),
                    { type: "info" }
                );
            }
        }
    }

    // ────────────────────────────────────────────────────────────────────────
    // Step 2 — Doctor
    // ────────────────────────────────────────────────────────────────────────

    /** Sets the specialization filter from the dropdown (null/"" = All) and reloads the doctor list. */
    async filterSpecialization(specId) {
        this.state.activeSpec = specId || null;
        // The previously selected doctor may not match the new filter, so drop
        // it - and its date/time, which only made sense for that doctor.
        this.state.selectedDoctor = null;
        this.clearDate();
        await this._loadDoctors();
    }

    /**
     * Switches the active doctor, resetting the previous doctor's date/time,
     * then pre-selects the first day this week with a free slot.
     */
    async selectDoctor(doctor) {
        if (this.state.selectedDoctor?.id === doctor.id) return;
        this.state.selectedDoctor = doctor;
        this.clearDate();
        const firstFree = this.weekDays.find((d) => d.free);
        if (firstFree) {
            await this._selectDateStr(firstFree.dateStr);
        }
    }

    async selectDay(day) {
        if (day.dateStr !== this.state.date) {
            await this._selectDateStr(day.dateStr);
        }
    }

    // ────────────────────────────────────────────────────────────────────────
    // Step 3 — Date & Time
    // ────────────────────────────────────────────────────────────────────────

    async _selectDateStr(dateStr) {
        this.state.date = dateStr;
        this.state.time = null;
        await this._loadBookedSlots();
    }

    selectTime(slot) {
        if (!slot.taken) this.state.time = slot.value;
    }

    // ────────────────────────────────────────────────────────────────────────
    // Navigation
    // ────────────────────────────────────────────────────────────────────────

    _handleKeydown(ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            if (this.state.camera.active) {
                this.stopCamera();
            } else {
                this.cancel();
            }
            return;
        }
        if (ev.key !== "Enter") return;

        // Allow Shift+Enter in textareas for newline
        if (ev.target.closest("textarea") && ev.shiftKey) return;

        // Do not intercept Enter if focused specifically on Cancel or camera actions
        if (ev.target.closest(".apt-cancel, .apt-sec-action, .apt-photo-actions")) return;

        if (this.state.camera.active) return;
        if (this.state.success || this.state.saving) return;

        if (this.canBook) {
            ev.preventDefault();
            this.confirm();
        }
    }

    cancel() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.appointment",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    // ────────────────────────────────────────────────────────────────────────
    // Save
    // ────────────────────────────────────────────────────────────────────────

    /**
     * Persists the booking: creates the new patient first (if any) so its id
     * is available as `patient_id` on the appointment, then creates the
     * appointment and navigates to its form view.
     */
    async confirm() {
        if (!this.canBook || this.state.saving) return;
        this.state.saving = true;
        try {
            let patientId = this.state.selectedPatient?.id;

            // Must create the patient before the appointment: the appointment
            // record requires an existing patient_id to point to.
            if (this.state.showNewForm) {
                const photo = this.state.newPatient.photo;
                [patientId] = await this.orm.create("hospital.patient", [{
                    name: this.state.newPatient.name,
                    gender: this.state.newPatient.gender,
                    phone: this.state.newPatient.phone || "",
                    // data URL -> base64 payload for the Image field
                    ...(photo ? { image_1920: photo.split(",")[1] } : {}),
                }]);
            }

            const [apptId] = await this.orm.create("hospital.appointment", [{
                patient_id: patientId,
                doctor_id: this.state.selectedDoctor.id,
                appointment_date: this.state.date,
                appointment_time: this.state.time,
                appointment_type: this.state.appointmentType,
                chief_complaint: this.state.chiefComplaint,
                ...(this.state.selectedReferralId ? { referral_id: this.state.selectedReferralId } : {}),
            }]);

            this.notification.add(_t("Appointment booked successfully."), { type: "success" });

            // Brief in-place celebration before handing off to the native
            // form, instead of navigating away immediately - the wizard
            // would otherwise unmount before anyone ever sees it.
            this.confettiPieces = buildConfetti();
            this.state.success = true;
            browser.setTimeout(() => {
                this.action.doAction({
                    type: "ir.actions.act_window",
                    res_model: "hospital.appointment",
                    res_id: apptId,
                    views: [[false, "form"]],
                    target: "current",
                });
            }, 1400);
        } catch (err) {
            const msg = err.data?.message || err.message || _t("Could not save appointment.");
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.saving = false;
        }
    }
}

registry.category("actions").add("medico_hospital_management.AppointmentBooking", AppointmentBooking);
