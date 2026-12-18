/** @odoo-module **/

/**
 * Patients dashboard (client action) - registrations, demographics,
 * admissions and visit frequency. Same conventions as the Overview:
 * KPI tiles use a fixed trailing 30-day window; each chart card owns an
 * independent PeriodFilter where a period makes sense (snapshots such as
 * gender/age/blood group have none).
 */

import { proxy, onWillStart, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import {
    FIXED_PERIOD_DAYS, todayStr, daysAgoStr, monthStartStr, shiftDateStr, formatDateLabel,
    makeCardPeriod, resolveCardRange, sparkline, ratio, computeDelta,
    PALETTE, CHART_GRID, HmsDashboardBase, dailySeries, trendText,
} from "../hospital_dashboard/dashboard_common";

const GENDER_LABEL = { male: _t("Male"), female: _t("Female"), other: _t("Other") };
const GENDER_COLOR = { male: PALETTE.blue, female: PALETTE.pink, other: PALETTE.violet };
const AGE_BUCKETS = [
    { label: "0–12", min: 0, max: 12 },
    { label: "13–19", min: 13, max: 19 },
    { label: "20–39", min: 20, max: 39 },
    { label: "40–59", min: 40, max: 59 },
    { label: "60+", min: 60, max: 999 },
];

export class PatientsDashboard extends HmsDashboardBase {
    static template = "medico_hospital_management.PatientsDashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.setupServices();
        this.state = proxy({
            loading: true,
            refreshing: false,
            canReadPatient: false,
            canReadOpd: false,
            canReadIpd: false,
            canReadAppointment: false,

            // KPIs (fixed window)
            totalPatients: 0,
            registrationsSpark: [],
            newThisMonth: 0,
            newMonthDelta: null,
            admittedNow: 0,
            admittedPct: 0,
            seenRecently: 0,
            seenPct: 0,
            avgAge: 0,

            // Card: Registrations trend
            regPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            regLoading: false,
            regLabels: [],
            regCounts: [],

            // Snapshot charts
            genderKeys: [], genderLabels: [], genderCounts: [],
            ageLabels: [], ageCounts: [],
            bloodKeys: [], bloodLabels: [], bloodCounts: [],
            cityLabels: [], cityCounts: [],

            // Card: Frequent visitors (OPD)
            visitPeriod: makeCardPeriod(90),
            visitLoading: false,
            visitIds: [], visitLabels: [], visitCounts: [],

            returningPct: 0,
            returningCount: 0,
            visitedCount: 0,

            // Tables
            recentPatients: [],
            admittedPatients: [],
            followUps: [],
        });

        onWillStart(async () => {
            try {
                const [p, o, i, a] = await Promise.all(
                    ["hospital.patient", "hospital.opd", "hospital.ipd", "hospital.appointment"].map(
                        (m) => user.checkAccessRight(m, "read").catch(() => false)
                    )
                );
                this.state.canReadPatient = p;
                this.state.canReadOpd = o;
                this.state.canReadIpd = i;
                this.state.canReadAppointment = a;
                await loadBundle("web.chartjs_lib");
                await this._loadAll();
            } finally {
                this.state.loading = false;
            }
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async _loadAll() {
        if (!this.state.canReadPatient) return;
        await Promise.all([
            this._loadKpis(),
            this._loadSnapshots(),
            this._loadRegCard(),
            this._loadVisitCard(),
            this._loadTables(),
        ]);
    }

    async _loadKpis() {
        const today = todayStr();
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const monthStart = monthStartStr();
        const prevMonthEnd = shiftDateStr(monthStart, -1);
        const prevMonthStart = `${prevMonthEnd.slice(0, 7)}-01`;

        const [total, regGroups, newMonth, newPrevMonth, admitted, seenGroups, ages] = await Promise.all([
            this.orm.searchCount("hospital.patient", []).catch(() => 0),
            this.orm.formattedReadGroup("hospital.patient",
                [["create_date", ">=", fixedStart], ["create_date", "<=", `${today} 23:59:59`]],
                ["create_date:day"], ["__count"], { order: "create_date:day asc" }).catch(() => []),
            this.orm.searchCount("hospital.patient", [["create_date", ">=", monthStart]]).catch(() => 0),
            this.orm.searchCount("hospital.patient",
                [["create_date", ">=", prevMonthStart], ["create_date", "<=", `${prevMonthEnd} 23:59:59`]]).catch(() => 0),
            this.state.canReadIpd
                ? this.orm.searchCount("hospital.ipd", [["state", "=", "admitted"]]).catch(() => 0)
                : Promise.resolve(0),
            this.state.canReadOpd
                ? this.orm.formattedReadGroup("hospital.opd",
                    [["date", ">=", fixedStart], ["date", "<=", today]],
                    ["patient_id"], ["__count"]).catch(() => [])
                : Promise.resolve([]),
            this.orm.searchRead("hospital.patient", [["age", ">", 0]], ["age"], { limit: 5000 }).catch(() => []),
        ]);

        this.state.totalPatients = total;
        this.state.registrationsSpark = sparkline(dailySeries(regGroups, fixedStart, today).values, 15);
        // Returning patients: of everyone seen in the window, how many came more than once.
        const visited = seenGroups.length;
        const returning = seenGroups.filter((g) => g.__count > 1).length;
        this.state.visitedCount = visited;
        this.state.returningCount = returning;
        this.state.returningPct = ratio(returning, visited);
        this.state.newThisMonth = newMonth;
        this.state.newMonthDelta = computeDelta(newMonth, newPrevMonth);
        this.state.admittedNow = admitted;
        this.state.admittedPct = ratio(admitted, total);
        this.state.seenRecently = seenGroups.length;
        this.state.seenPct = ratio(seenGroups.length, total);
        this.state.avgAge = ages.length ? Math.round(ages.reduce((s, r) => s + r.age, 0) / ages.length) : 0;
    }

    async _loadSnapshots() {
        const [genderGroups, bloodGroups, cityGroups, ages] = await Promise.all([
            this.orm.formattedReadGroup("hospital.patient", [], ["gender"], ["__count"]).catch(() => []),
            this.orm.formattedReadGroup("hospital.patient", [["blood_group", "!=", false]], ["blood_group"], ["__count"]).catch(() => []),
            this.orm.formattedReadGroup("hospital.patient", [["city", "!=", false]], ["city"], ["__count"],
                { order: "__count desc", limit: 8 }).catch(() => []),
            this.orm.searchRead("hospital.patient", [["age", ">", 0]], ["age"], { limit: 5000 }).catch(() => []),
        ]);

        this.state.genderKeys = genderGroups.map((g) => g.gender);
        this.state.genderLabels = genderGroups.map((g) => GENDER_LABEL[g.gender] || _t("Unspecified"));
        this.state.genderCounts = genderGroups.map((g) => g.__count);

        this.state.bloodKeys = bloodGroups.map((g) => g.blood_group);
        this.state.bloodLabels = bloodGroups.map((g) => g.blood_group);
        this.state.bloodCounts = bloodGroups.map((g) => g.__count);

        this.state.cityLabels = cityGroups.map((g) => g.city);
        this.state.cityCounts = cityGroups.map((g) => g.__count);

        const buckets = AGE_BUCKETS.map(() => 0);
        for (const r of ages) {
            const idx = AGE_BUCKETS.findIndex((b) => r.age >= b.min && r.age <= b.max);
            if (idx >= 0) buckets[idx] += 1;
        }
        this.state.ageLabels = AGE_BUCKETS.map((b) => b.label);
        this.state.ageCounts = buckets;
    }

    async _loadRegCard() {
        this.state.regLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.regPeriod);
            const groups = await this.orm.formattedReadGroup("hospital.patient",
                [["create_date", ">=", start], ["create_date", "<=", `${end} 23:59:59`]],
                ["create_date:day"], ["__count"], { order: "create_date:day asc" }).catch(() => []);
            this.state.regLabels = groups.map((g) => g["create_date:day"][0]);
            this.state.regCounts = groups.map((g) => g.__count);
        } finally {
            this.state.regLoading = false;
        }
    }

    async _loadVisitCard() {
        if (!this.state.canReadOpd) return;
        this.state.visitLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.visitPeriod);
            const groups = await this.orm.formattedReadGroup("hospital.opd",
                [["date", ">=", start], ["date", "<=", end], ["state", "!=", "cancelled"]],
                ["patient_id"], ["__count"], { order: "__count desc", limit: 8 }).catch(() => []);
            this.state.visitIds = groups.map((g) => g.patient_id && g.patient_id[0]);
            this.state.visitLabels = groups.map((g) => (g.patient_id && g.patient_id[1]) || _t("Unknown"));
            this.state.visitCounts = groups.map((g) => g.__count);
        } finally {
            this.state.visitLoading = false;
        }
    }

    async _loadTables() {
        const today = todayStr();
        const [recent, admitted, followUps] = await Promise.all([
            this.orm.searchRead("hospital.patient", [],
                ["name", "patient_ref", "age", "gender", "phone", "mobile", "create_date"],
                { order: "create_date desc", limit: 8 }).catch(() => []),
            this.state.canReadIpd
                ? this.orm.searchRead("hospital.ipd", [["state", "=", "admitted"]],
                    ["name", "patient_id", "doctor_id", "ward_id", "bed_id", "admission_date", "days_admitted"],
                    { order: "admission_date desc", limit: 8 }).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadOpd
                ? this.orm.searchRead("hospital.opd",
                    [["follow_up_date", ">=", today], ["follow_up_date", "<=", shiftDateStr(today, 7)], ["state", "!=", "cancelled"]],
                    ["name", "patient_id", "doctor_id", "follow_up_date", "diagnosis"],
                    { order: "follow_up_date asc", limit: 8 }).catch(() => [])
                : Promise.resolve([]),
        ]);
        this.state.recentPatients = recent;
        this.state.admittedPatients = admitted;
        this.state.followUps = followUps;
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
            { id: "total", label: _t("Total Patients"), value: this.formatNumber(s.totalPatients), model: "hospital.patient",
              spark: s.registrationsSpark, footer: _t("Registrations, last 30 days"), footerHint: _t("All active patient records") },
            { id: "new", label: _t("New This Month"), value: s.newThisMonth, model: "hospital.patient",
              domain: [["create_date", ">=", monthStartStr()]], delta: s.newMonthDelta,
              footer: trendText(s.newMonthDelta, _t("last month")), footerHint: _t("Registered since the 1st") },
        ];
        if (s.canReadIpd) {
            list.push({ id: "admitted", label: _t("Currently Admitted"), value: s.admittedNow, model: "hospital.ipd",
                domain: [["state", "=", "admitted"]], progress: s.admittedPct,
                footer: _t("%s%% of all patients", s.admittedPct), footerHint: _t("Inpatients on a ward right now") });
        }
        if (s.canReadOpd) {
            list.push({ id: "seen", label: _t("Seen in Last 30 Days"), value: s.seenRecently, model: "hospital.opd",
                domain: [["date", ">=", daysAgoStr(FIXED_PERIOD_DAYS)]], progress: s.seenPct,
                footer: _t("%s%% of the patient base", s.seenPct), footerHint: _t("Distinct patients with an OPD visit") });
            list.push({ id: "returning", label: _t("Returning Patients"), value: s.returningCount, model: "hospital.opd",
                domain: [["date", ">=", daysAgoStr(FIXED_PERIOD_DAYS)]], progress: s.returningPct,
                footer: _t("%s%% of patients seen came back", s.returningPct), footerHint: _t("%s patients visited in 30 days", s.visitedCount) });
        }
        list.push({ id: "age", label: _t("Average Age"), value: s.avgAge ? _t("%s yrs", s.avgAge) : "—", model: "hospital.patient",
            footer: _t("Across patients with a recorded age"), footerHint: _t("Excludes records without date of birth") });
        return list;
    }

    // ── Chart configs (always spread state arrays - see ChartWidget) ──── //

    get regChartConfig() {
        return {
            type: "bar",
            data: {
                labels: this.state.regLabels.map(formatDateLabel),
                datasets: [{ label: _t("Registrations"), data: [...this.state.regCounts],
                    backgroundColor: PALETTE.teal, borderRadius: 6, maxBarThickness: 28 }],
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

    get genderChartConfig() {
        const total = this.state.genderCounts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: {
                labels: [...this.state.genderLabels],
                datasets: [{ data: [...this.state.genderCounts],
                    backgroundColor: this.state.genderKeys.map((k) => GENDER_COLOR[k] || PALETTE.secondary),
                    borderWidth: 3, borderColor: "#fff", hoverOffset: 6 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false, cutout: "65%",
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const key = this.state.genderKeys[els[0].index];
                    this.openModel("hospital.patient", key ? [["gender", "=", key]] : [["gender", "=", false]]);
                },
                onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
                plugins: {
                    legend: { position: "bottom", labels: { padding: 16, usePointStyle: true, font: { size: 11 } } },
                    tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${ctx.raw} (${total ? Math.round(ctx.raw * 100 / total) : 0}%)` } },
                },
            },
        };
    }

    get ageChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.ageLabels],
                datasets: [{ label: _t("Patients"), data: [...this.state.ageCounts],
                    backgroundColor: PALETTE.vivid8.slice(0, 5), borderRadius: 8, maxBarThickness: 44 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const b = AGE_BUCKETS[els[0].index];
                    this.openModel("hospital.patient", [["age", ">=", b.min], ["age", "<=", b.max]], _t("Patients aged %s", b.label));
                },
                onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
                plugins: { legend: { display: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    x: { grid: { display: false } },
                },
            },
        };
    }

    get bloodChartConfig() {
        const total = this.state.bloodCounts.reduce((a, b) => a + b, 0);
        return {
            type: "polarArea",
            data: {
                labels: [...this.state.bloodLabels],
                datasets: [{ data: [...this.state.bloodCounts],
                    backgroundColor: PALETTE.vivid8.map((c) => `${c}CC`), borderColor: "#fff", borderWidth: 2 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const key = this.state.bloodKeys[els[0].index];
                    if (key) this.openModel("hospital.patient", [["blood_group", "=", key]]);
                },
                onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
                scales: { r: { ticks: { display: false }, grid: { color: CHART_GRID } } },
                plugins: {
                    legend: { position: "bottom", labels: { padding: 14, usePointStyle: true, font: { size: 11 } } },
                    tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${ctx.raw} (${total ? Math.round(ctx.raw * 100 / total) : 0}%)` } },
                },
            },
        };
    }

    get cityChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.cityLabels],
                datasets: [{ label: _t("Patients"), data: [...this.state.cityCounts],
                    backgroundColor: PALETTE.indigo, borderRadius: 6, maxBarThickness: 22 }],
            },
            options: {
                indexAxis: "y", responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const city = this.state.cityLabels[els[0].index];
                    if (city) this.openModel("hospital.patient", [["city", "=", city]], _t("Patients in %s", city));
                },
                onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    y: { grid: { display: false } },
                },
            },
        };
    }

    get visitChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.visitLabels],
                datasets: [{ label: _t("OPD visits"), data: [...this.state.visitCounts],
                    backgroundColor: PALETTE.amber, borderRadius: 6, maxBarThickness: 22 }],
            },
            options: {
                indexAxis: "y", responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const id = this.state.visitIds[els[0].index];
                    if (id) this.openRecord("hospital.patient", id);
                },
                onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    y: { grid: { display: false } },
                },
            },
        };
    }

    // ── Formatting ────────────────────────────────────────────────────── //

    genderLabel(g) {
        return GENDER_LABEL[g] || "—";
    }

    formatDate(raw) {
        if (!raw) return "—";
        return formatDateLabel(String(raw));
    }
}

registry.category("actions").add("medico_hospital_management.PatientsDashboard", PatientsDashboard);
