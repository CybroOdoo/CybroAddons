/** @odoo-module **/

/**
 * Doctors dashboard (client action) - workload, outcomes, specializations,
 * fees and experience across the medical staff. Same conventions as the
 * Overview: KPI tiles use a fixed trailing 30-day window; chart cards own
 * independent PeriodFilters where a period makes sense.
 */

import { proxy, onWillStart, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import {
    FIXED_PERIOD_DAYS, todayStr, daysAgoStr, formatDateLabel,
    makeCardPeriod, resolveCardRange, sparkline, ratio,
    PALETTE, CHART_GRID, APPT_STATE_COLOR, HmsDashboardBase, dailySeries, shiftDateStr,
    DOCTOR_DOMAIN,
} from "../hospital_dashboard/dashboard_common";

const EXPERIENCE_BUCKETS = [
    { label: _t("0–2 yrs"), min: 0, max: 2 },
    { label: _t("3–5 yrs"), min: 3, max: 5 },
    { label: _t("6–10 yrs"), min: 6, max: 10 },
    { label: _t("11–20 yrs"), min: 11, max: 20 },
    { label: _t("20+ yrs"), min: 21, max: 999 },
];

export class DoctorsDashboard extends HmsDashboardBase {
    static template = "medico_hospital_management.DoctorsDashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.setupServices();
        this.state = proxy({
            loading: true,
            refreshing: false,
            canReadDoctor: false,
            canReadAppointment: false,
            canReadOpd: false,
            canReadPrescription: false,

            // KPIs
            totalDoctors: 0,
            activeDoctors: 0,
            activePct: 0,
            specializationCount: 0,
            specializedPct: 0,
            avgFee: 0,
            aboveAvgFeePct: 0,
            appointments30: 0,
            appointmentsSpark: [],
            avgPerDoctor: 0,

            // Card: appointments per doctor
            loadPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            loadLoading: false,
            loadIds: [], loadLabels: [], loadCounts: [],

            // Card: outcome by doctor (stacked)
            outcomePeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            outcomeLoading: false,
            outcomeIds: [], outcomeLabels: [], outcomeDone: [], outcomeCancelled: [], outcomeOpen: [],

            // Card: OPD consultations trend
            opdPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            opdLoading: false,
            opdLabels: [], opdCounts: [],

            // Snapshots
            specLabels: [], specCounts: [], specIds: [],
            feeIds: [], feeLabels: [], feeValues: [],
            expLabels: [], expCounts: [],

            // Card: online consultations per doctor
            canReadOnline: false,
            onlinePeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            onlineLoading: false,
            onlineIds: [], onlineLabels: [], onlineCounts: [],

            // Tables
            leaderboard: [],
            todaySchedule: [],
            upcomingOnline: [],
        });

        onWillStart(async () => {
            try {
                const [d, a, o, p, on] = await Promise.all(
                    ["hr.employee", "hospital.appointment", "hospital.opd", "hospital.prescription", "hospital.online.consultation"].map(
                        (m) => user.checkAccessRight(m, "read").catch(() => false)
                    )
                );
                this.state.canReadDoctor = d;
                this.state.canReadAppointment = a;
                this.state.canReadOpd = o;
                this.state.canReadPrescription = p;
                this.state.canReadOnline = on;
                await loadBundle("web.chartjs_lib");
                await this._loadAll();
            } finally {
                this.state.loading = false;
            }
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async _loadAll() {
        if (!this.state.canReadDoctor) return;
        await Promise.all([
            this._loadKpisAndSnapshots(),
            this._loadLoadCard(),
            this._loadOutcomeCard(),
            this._loadOpdCard(),
            this._loadOnlineCard(),
            this._loadTables(),
        ]);
    }

    async _loadOnlineCard() {
        if (!this.state.canReadOnline) return;
        this.state.onlineLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.onlinePeriod);
            const groups = await this.orm.formattedReadGroup("hospital.online.consultation",
                [["scheduled_datetime", ">=", `${start} 00:00:00`], ["scheduled_datetime", "<=", `${end} 23:59:59`],
                 ["state", "!=", "cancelled"], ["doctor_id", "!=", false]],
                ["doctor_id"], ["__count"], { order: "__count desc", limit: 10 }).catch(() => []);
            this.state.onlineIds = groups.map((g) => g.doctor_id[0]);
            this.state.onlineLabels = groups.map((g) => g.doctor_id[1]);
            this.state.onlineCounts = groups.map((g) => g.__count);
        } finally {
            this.state.onlineLoading = false;
        }
    }

    async _loadKpisAndSnapshots() {
        const today = todayStr();
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const [doctors, specs, apptByDoctor, apptByDay] = await Promise.all([
            this.orm.searchRead("hr.employee", DOCTOR_DOMAIN,
                ["name", "specialization_ids", "consultation_fee", "experience_years"], { limit: 2000 }).catch(() => []),
            this.orm.searchRead("hospital.specialization", [], ["name"]).catch(() => []),
            this.state.canReadAppointment
                ? this.orm.formattedReadGroup("hospital.appointment",
                    [["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today]],
                    ["doctor_id"], ["__count"]).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadAppointment
                ? this.orm.formattedReadGroup("hospital.appointment",
                    [["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today]],
                    ["appointment_date:day"], ["__count"], { order: "appointment_date:day asc" }).catch(() => [])
                : Promise.resolve([]),
        ]);

        const total = doctors.length;
        const withSpec = doctors.filter((d) => d.specialization_ids.length).length;
        const fees = doctors.map((d) => d.consultation_fee || 0);
        const avgFee = total ? fees.reduce((a, b) => a + b, 0) / total : 0;
        const activeIds = new Set(apptByDoctor.map((g) => g.doctor_id && g.doctor_id[0]).filter(Boolean));
        const appts30 = apptByDoctor.reduce((s, g) => s + g.__count, 0);

        this.state.totalDoctors = total;
        this.state.activeDoctors = activeIds.size;
        this.state.activePct = ratio(activeIds.size, total);
        this.state.specializationCount = specs.length;
        this.state.specializedPct = ratio(withSpec, total);
        this.state.avgFee = avgFee;
        this.state.aboveAvgFeePct = ratio(fees.filter((f) => f > avgFee).length, total);
        this.state.appointments30 = appts30;
        this.state.appointmentsSpark = sparkline(dailySeries(apptByDay, fixedStart, today).values, 15);
        this.state.avgPerDoctor = total ? Math.round((appts30 / total) * 10) / 10 : 0;

        // Doctors by specialization (client-side count over the m2m).
        const specName = Object.fromEntries(specs.map((s) => [s.id, s.name]));
        const specCount = {};
        for (const d of doctors) {
            for (const sid of d.specialization_ids) {
                specCount[sid] = (specCount[sid] || 0) + 1;
            }
        }
        const specSorted = Object.entries(specCount).sort((a, b) => b[1] - a[1]).slice(0, 8);
        this.state.specIds = specSorted.map(([sid]) => Number(sid));
        this.state.specLabels = specSorted.map(([sid]) => specName[sid] || _t("Unknown"));
        this.state.specCounts = specSorted.map(([, n]) => n);

        // Fee by doctor (top 10 by fee).
        const feeSorted = [...doctors].filter((d) => d.consultation_fee).sort((a, b) => b.consultation_fee - a.consultation_fee).slice(0, 10);
        this.state.feeIds = feeSorted.map((d) => d.id);
        this.state.feeLabels = feeSorted.map((d) => d.name);
        this.state.feeValues = feeSorted.map((d) => d.consultation_fee);

        // Experience buckets.
        const buckets = EXPERIENCE_BUCKETS.map(() => 0);
        for (const d of doctors) {
            const y = d.experience_years || 0;
            const idx = EXPERIENCE_BUCKETS.findIndex((b) => y >= b.min && y <= b.max);
            if (idx >= 0) buckets[idx] += 1;
        }
        this.state.expLabels = EXPERIENCE_BUCKETS.map((b) => b.label);
        this.state.expCounts = buckets;
    }

    async _loadLoadCard() {
        if (!this.state.canReadAppointment) return;
        this.state.loadLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.loadPeriod);
            const groups = await this.orm.formattedReadGroup("hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end], ["doctor_id", "!=", false]],
                ["doctor_id"], ["__count"], { order: "__count desc", limit: 10 }).catch(() => []);
            this.state.loadIds = groups.map((g) => g.doctor_id[0]);
            this.state.loadLabels = groups.map((g) => g.doctor_id[1]);
            this.state.loadCounts = groups.map((g) => g.__count);
        } finally {
            this.state.loadLoading = false;
        }
    }

    async _loadOutcomeCard() {
        if (!this.state.canReadAppointment) return;
        this.state.outcomeLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.outcomePeriod);
            const groups = await this.orm.formattedReadGroup("hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end], ["doctor_id", "!=", false]],
                ["doctor_id", "state"], ["__count"]).catch(() => []);
            const per = new Map();
            for (const g of groups) {
                const [id, name] = g.doctor_id;
                if (!per.has(id)) per.set(id, { name, done: 0, cancelled: 0, open: 0, total: 0 });
                const row = per.get(id);
                if (g.state === "done") row.done += g.__count;
                else if (g.state === "cancelled") row.cancelled += g.__count;
                else row.open += g.__count;
                row.total += g.__count;
            }
            const rows = [...per.entries()].sort((a, b) => b[1].total - a[1].total).slice(0, 8);
            this.state.outcomeIds = rows.map(([id]) => id);
            this.state.outcomeLabels = rows.map(([, r]) => r.name);
            this.state.outcomeDone = rows.map(([, r]) => r.done);
            this.state.outcomeCancelled = rows.map(([, r]) => r.cancelled);
            this.state.outcomeOpen = rows.map(([, r]) => r.open);
        } finally {
            this.state.outcomeLoading = false;
        }
    }

    async _loadOpdCard() {
        if (!this.state.canReadOpd) return;
        this.state.opdLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.opdPeriod);
            const groups = await this.orm.formattedReadGroup("hospital.opd",
                [["date", ">=", start], ["date", "<=", end]],
                ["date:day"], ["__count"], { order: "date:day asc" }).catch(() => []);
            this.state.opdLabels = groups.map((g) => g["date:day"][0]);
            this.state.opdCounts = groups.map((g) => g.__count);
        } finally {
            this.state.opdLoading = false;
        }
    }

    async _loadTables() {
        const today = todayStr();
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const [doctors, specs, apptGroups, opdGroups, rxGroups, todayAppts, upcomingOnline] = await Promise.all([
            this.orm.searchRead("hr.employee", DOCTOR_DOMAIN,
                ["name", "hospital_ref", "specialization_ids", "consultation_fee"], { order: "name asc", limit: 500 }).catch(() => []),
            this.orm.searchRead("hospital.specialization", [], ["name"]).catch(() => []),
            this.state.canReadAppointment
                ? this.orm.formattedReadGroup("hospital.appointment",
                    [["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today]],
                    ["doctor_id"], ["__count"]).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadOpd
                ? this.orm.formattedReadGroup("hospital.opd",
                    [["date", ">=", fixedStart], ["date", "<=", today]],
                    ["doctor_id"], ["__count"]).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadPrescription
                ? this.orm.formattedReadGroup("hospital.prescription",
                    [["date", ">=", fixedStart], ["date", "<=", today]],
                    ["doctor_id"], ["__count"]).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadAppointment
                ? this.orm.searchRead("hospital.appointment",
                    [["appointment_date", "=", today], ["state", "!=", "cancelled"]],
                    ["doctor_id", "appointment_time"], { limit: 2000 }).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadOnline
                ? this.orm.searchRead("hospital.online.consultation",
                    [["state", "in", ["scheduled", "in_progress"]], ["scheduled_datetime", ">=", `${today} 00:00:00`],
                     ["scheduled_datetime", "<=", `${shiftDateStr(today, 7)} 23:59:59`]],
                    ["name", "patient_id", "doctor_id", "scheduled_datetime", "duration", "state", "call_active"],
                    { order: "scheduled_datetime asc", limit: 8 }).catch(() => [])
                : Promise.resolve([]),
        ]);
        this.state.upcomingOnline = upcomingOnline;
        const specName = Object.fromEntries(specs.map((s) => [s.id, s.name]));
        const toMap = (groups) => Object.fromEntries(groups.filter((g) => g.doctor_id).map((g) => [g.doctor_id[0], g.__count]));
        const appts = toMap(apptGroups), opds = toMap(opdGroups), rxs = toMap(rxGroups);

        this.state.leaderboard = doctors
            .map((d) => ({
                id: d.id, name: d.name, ref: d.hospital_ref, fee: d.consultation_fee,
                specs: d.specialization_ids.map((sid) => specName[sid]).filter(Boolean),
                appointments: appts[d.id] || 0, opd: opds[d.id] || 0, prescriptions: rxs[d.id] || 0,
            }))
            .sort((a, b) => b.appointments - a.appointments || b.opd - a.opd)
            .slice(0, 10);

        const byDoctor = new Map();
        for (const a of todayAppts) {
            if (!a.doctor_id) continue;
            const [id, name] = a.doctor_id;
            if (!byDoctor.has(id)) byDoctor.set(id, { id, name, count: 0, first: null, last: null });
            const row = byDoctor.get(id);
            row.count += 1;
            const t = a.appointment_time || 0;
            row.first = row.first === null ? t : Math.min(row.first, t);
            row.last = row.last === null ? t : Math.max(row.last, t);
        }
        this.state.todaySchedule = [...byDoctor.values()].sort((a, b) => b.count - a.count);
    }

    async refresh() {
        this.state.refreshing = true;
        try {
            await this._loadAll();
        } finally {
            this.state.refreshing = false;
        }
    }

    // ── KPIs ──────────────────────────────────────────────────────────── //

    get kpis() {
        const s = this.state;
        const list = [
            { id: "doctors", label: _t("Doctors"), value: s.totalDoctors, model: "hr.employee",
              action: "medico_hospital_management.action_hospital_doctor", domain: DOCTOR_DOMAIN, progress: s.activePct,
              footer: _t("%s saw patients in the last 30 days", s.activeDoctors), footerHint: _t("Active share of the medical staff") },
            { id: "specs", label: _t("Specializations"), value: s.specializationCount, model: "hospital.specialization", progress: s.specializedPct,
              action: "medico_hospital_management.action_hospital_specialization",
              footer: _t("%s%% of doctors have one assigned", s.specializedPct), footerHint: _t("Configured medical departments") },
            { id: "fee", label: _t("Avg Consultation Fee"), value: this.formatCurrency(s.avgFee), money: true, model: "hr.employee",
              action: "medico_hospital_management.action_hospital_doctor", domain: DOCTOR_DOMAIN, progress: s.aboveAvgFeePct,
              footer: _t("%s%% of doctors charge above average", s.aboveAvgFeePct), footerHint: _t("Mean of configured consultation fees") },
        ];
        if (s.canReadAppointment) {
            list.push({ id: "appts", label: _t("Appointments (30 days)"), value: s.appointments30, model: "hospital.appointment",
                domain: [["appointment_date", ">=", daysAgoStr(FIXED_PERIOD_DAYS)]], spark: s.appointmentsSpark,
                footer: _t("%s per doctor on average", s.avgPerDoctor), footerHint: _t("Daily volume across all doctors") });
        }
        return list;
    }

    // ── Chart configs ─────────────────────────────────────────────────── //

    _hoverCursor(evt, els) {
        evt.native.target.style.cursor = els.length ? "pointer" : "default";
    }

    get loadChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.loadLabels],
                datasets: [{ label: _t("Appointments"), data: [...this.state.loadCounts],
                    backgroundColor: PALETTE.teal, borderRadius: 6, maxBarThickness: 22 }],
            },
            options: {
                indexAxis: "y", responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.loadIds[els[0].index];
                    const { start, end } = resolveCardRange(this.state.loadPeriod);
                    if (id) this.openModel("hospital.appointment",
                        [["doctor_id", "=", id], ["appointment_date", ">=", start], ["appointment_date", "<=", end]],
                        _t("Appointments · %s", this.state.loadLabels[els[0].index]));
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    y: { grid: { display: false } },
                },
            },
        };
    }

    get outcomeChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.outcomeLabels],
                datasets: [
                    { label: _t("Completed"), data: [...this.state.outcomeDone], backgroundColor: APPT_STATE_COLOR.done, borderRadius: 4, maxBarThickness: 26 },
                    { label: _t("Open"), data: [...this.state.outcomeOpen], backgroundColor: APPT_STATE_COLOR.confirmed, borderRadius: 4, maxBarThickness: 26 },
                    { label: _t("Cancelled"), data: [...this.state.outcomeCancelled], backgroundColor: APPT_STATE_COLOR.cancelled, borderRadius: 4, maxBarThickness: 26 },
                ],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.outcomeIds[els[0].index];
                    const { start, end } = resolveCardRange(this.state.outcomePeriod);
                    if (id) this.openModel("hospital.appointment",
                        [["doctor_id", "=", id], ["appointment_date", ">=", start], ["appointment_date", "<=", end]]);
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: { legend: { position: "bottom", labels: { usePointStyle: true, padding: 14, font: { size: 11 } } } },
                scales: {
                    x: { stacked: true, grid: { display: false }, ticks: { maxRotation: 0, autoSkip: false, font: { size: 10 } } },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                },
            },
        };
    }

    get specChartConfig() {
        const total = this.state.specCounts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: {
                labels: [...this.state.specLabels],
                datasets: [{ data: [...this.state.specCounts], backgroundColor: PALETTE.vivid8, borderWidth: 3, borderColor: "#fff", hoverOffset: 6 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false, cutout: "62%",
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.specIds[els[0].index];
                    if (id) this.openModel("hr.employee", [...DOCTOR_DOMAIN, ["specialization_ids", "in", [id]]], _t("Doctors · %s", this.state.specLabels[els[0].index]));
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: {
                    legend: { position: "bottom", labels: { padding: 12, usePointStyle: true, font: { size: 11 } } },
                    tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${ctx.raw} (${total ? Math.round(ctx.raw * 100 / total) : 0}%)` } },
                },
            },
        };
    }

    get feeChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.feeLabels],
                datasets: [{ label: _t("Consultation fee"), data: [...this.state.feeValues],
                    backgroundColor: PALETTE.green, borderRadius: 6, maxBarThickness: 26 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.feeIds[els[0].index];
                    if (id) this.openRecord("hr.employee", id);
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: (ctx) => this.formatCurrency(ctx.raw) } },
                },
                scales: {
                    y: { beginAtZero: true, grid: { color: CHART_GRID }, ticks: { callback: (v) => this.formatCurrency(v) } },
                    x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: false, font: { size: 10 } } },
                },
            },
        };
    }

    get expChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.expLabels],
                datasets: [{ label: _t("Doctors"), data: [...this.state.expCounts],
                    backgroundColor: PALETTE.vivid8.slice(0, 5), borderRadius: 8, maxBarThickness: 44 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const b = EXPERIENCE_BUCKETS[els[0].index];
                    this.openModel("hr.employee", [...DOCTOR_DOMAIN, ["experience_years", ">=", b.min], ["experience_years", "<=", b.max]], _t("Doctors · %s", b.label));
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: { legend: { display: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    x: { grid: { display: false } },
                },
            },
        };
    }

    get opdChartConfig() {
        return {
            type: "line",
            data: {
                labels: this.state.opdLabels.map(formatDateLabel),
                datasets: [{ label: _t("OPD consultations"), data: [...this.state.opdCounts],
                    borderColor: PALETTE.indigo, backgroundColor: PALETTE.indigoLt, fill: true, tension: 0.4,
                    pointRadius: 3, pointHoverRadius: 6, borderWidth: 2 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { mode: "index", intersect: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 }, grid: { color: CHART_GRID } },
                    x: { ticks: { maxTicksLimit: 14 }, grid: { display: false } },
                },
            },
        };
    }

    get onlineChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.onlineLabels],
                datasets: [{ label: _t("Online consultations"), data: [...this.state.onlineCounts],
                    backgroundColor: PALETTE.rose, borderRadius: 6, maxBarThickness: 22 }],
            },
            options: {
                indexAxis: "y", responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.onlineIds[els[0].index];
                    if (id) this.openModel("hospital.online.consultation", [["doctor_id", "=", id]], _t("Online consultations · %s", this.state.onlineLabels[els[0].index]));
                },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    y: { grid: { display: false } },
                },
            },
        };
    }

    formatDateTime(raw) {
        if (!raw) return "—";
        const [d, t] = String(raw).split(" ");
        return `${formatDateLabel(d)} · ${(t || "").slice(0, 5)}`;
    }

    openDoctorAppointmentsToday(doctorId) {
        this.openModel("hospital.appointment",
            [["doctor_id", "=", doctorId], ["appointment_date", "=", todayStr()]], _t("Today's appointments"));
    }
}

registry.category("actions").add("medico_hospital_management.DoctorsDashboard", DoctorsDashboard);
