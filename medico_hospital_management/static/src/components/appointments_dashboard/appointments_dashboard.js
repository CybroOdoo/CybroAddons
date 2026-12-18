/** @odoo-module **/

/**
 * Appointments dashboard (client action) - volume, status mix, timing
 * (hour of day, weekday), types, priorities, and today's / upcoming
 * schedules. Same conventions as the Overview: KPI tiles use a fixed
 * window; chart cards own independent PeriodFilters.
 */

import { proxy, onWillStart, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import {
    FIXED_PERIOD_DAYS, toISO, todayStr, daysAgoStr, shiftDateStr, formatDateLabel,
    makeCardPeriod, resolveCardRange, sparkline, ratio, computeDelta,
    WEEKDAY_SHORT, WEEKDAY_DISPLAY_ORDER, APPT_TYPE_LABEL, APPT_STATE_LABEL, APPT_STATE_COLOR,
    PALETTE, CHART_GRID, HmsDashboardBase, dailySeries, trendText,
} from "../hospital_dashboard/dashboard_common";

const PRIORITY_LABEL = { "0": _t("Normal"), "1": _t("Urgent"), "2": _t("Emergency") };
const PRIORITY_COLOR = { "0": PALETTE.teal, "1": PALETTE.amber, "2": PALETTE.rose };
const HOURS = Array.from({ length: 13 }, (_, i) => 8 + i); // 08:00 .. 20:00

function weekStartStr() {
    const d = new Date();
    const day = (d.getDay() + 6) % 7; // Monday = 0
    d.setDate(d.getDate() - day);
    return toISO(d);
}

export class AppointmentsDashboard extends HmsDashboardBase {
    static template = "medico_hospital_management.AppointmentsDashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.setupServices();
        this.state = proxy({
            loading: true,
            refreshing: false,
            canReadAppointment: false,

            // KPIs
            today: 0, todayDelta: null, todaySpark: [],
            week: 0, weekDonePct: 0,
            pending: 0, pendingPct: 0,
            completionPct: 0, completed30: 0,
            cancelPct: 0, cancelled30: 0,

            // Card: trend (total + completed)
            trendPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            trendLoading: false,
            trendLabels: [], trendTotal: [], trendDone: [],

            // Card: status
            statusPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            statusLoading: false,
            statusKeys: [], statusLabels: [], statusCounts: [],

            // Card: type
            typePeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            typeLoading: false,
            typeKeys: [], typeLabels: [], typeCounts: [],

            // Card: hour of day
            hourPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            hourLoading: false,
            hourCounts: [],

            // Card: weekday
            weekdayPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            weekdayLoading: false,
            weekdayLabels: [], weekdayCounts: [],

            // Card: priority
            priorityPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            priorityLoading: false,
            priorityKeys: [], priorityLabels: [], priorityCounts: [],

            // Online consultations (video)
            canReadOnline: false,
            onlineToday: 0,
            onlineWeek: 0,

            // Card: cancellations trend & details
            cancelPeriod: makeCardPeriod(FIXED_PERIOD_DAYS),
            cancelLoading: false,
            cancelLabels: [], cancelCounts: [],
            cancelRows: [],
            cancelView: "details",

            // Tables
            todayAppts: [],
            upcoming: [],
            utilization: [],
        });

        onWillStart(async () => {
            try {
                [this.state.canReadAppointment, this.state.canReadOnline] = await Promise.all([
                    user.checkAccessRight("hospital.appointment", "read").catch(() => false),
                    user.checkAccessRight("hospital.online.consultation", "read").catch(() => false),
                ]);
                await loadBundle("web.chartjs_lib");
                await this._loadAll();
            } finally {
                this.state.loading = false;
            }
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async _loadAll() {
        if (!this.state.canReadAppointment) return;
        await Promise.all([
            this._loadKpis(),
            this._loadTrendCard(),
            this._loadStatusCard(),
            this._loadTypeCard(),
            this._loadHourCard(),
            this._loadWeekdayCard(),
            this._loadPriorityCard(),
            this._loadCancelCard(),
            this._loadTables(),
            this._loadOnline(),
        ]);
    }

    async _loadOnline() {
        if (!this.state.canReadOnline) return;
        const today = todayStr();
        const [todayN, weekN] = await Promise.all([
            this.orm.searchCount("hospital.online.consultation",
                [["scheduled_datetime", ">=", `${today} 00:00:00`], ["scheduled_datetime", "<=", `${today} 23:59:59`], ["state", "!=", "cancelled"]]).catch(() => 0),
            this.orm.searchCount("hospital.online.consultation",
                [["scheduled_datetime", ">=", `${today} 00:00:00`], ["scheduled_datetime", "<=", `${shiftDateStr(today, 7)} 23:59:59`], ["state", "in", ["scheduled", "in_progress"]]]).catch(() => 0),
        ]);
        this.state.onlineToday = todayN;
        this.state.onlineWeek = weekN;
    }

    async _loadCancelCard() {
        this.state.cancelLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.cancelPeriod);
            const domain = [...this._range(this.state.cancelPeriod), ["state", "=", "cancelled"]];
            const [groups, cancelRows] = await Promise.all([
                this.orm.formattedReadGroup("hospital.appointment",
                    domain,
                    ["appointment_date:day"], ["__count"], { order: "appointment_date:day asc" }).catch(() => []),
                this.orm.searchRead("hospital.appointment",
                    domain,
                    ["id", "name", "patient_id", "doctor_id", "appointment_date", "appointment_time", "appointment_type", "priority", "notes", "chief_complaint"],
                    { order: "appointment_date desc, appointment_time desc", limit: 20 }).catch(() => []),
            ]);
            const series = dailySeries(groups, start, end);
            this.state.cancelLabels = series.labels;
            this.state.cancelCounts = series.values;
            this.state.cancelRows = cancelRows;
        } finally {
            this.state.cancelLoading = false;
        }
    }

    _range(period) {
        const { start, end } = resolveCardRange(period);
        return [["appointment_date", ">=", start], ["appointment_date", "<=", end]];
    }

    async _loadKpis() {
        const today = todayStr();
        const yesterday = daysAgoStr(1);
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const weekStart = weekStartStr();
        const weekEnd = shiftDateStr(weekStart, 6);
        const count = (domain) => this.orm.searchCount("hospital.appointment", domain).catch(() => 0);

        const [todayN, yesterdayN, sparkGroups, weekN, weekDoneN, pendingN, futureN, total30, done30, cancelled30] = await Promise.all([
            count([["appointment_date", "=", today]]),
            count([["appointment_date", "=", yesterday]]),
            this.orm.formattedReadGroup("hospital.appointment",
                [["appointment_date", ">=", daysAgoStr(13)], ["appointment_date", "<=", today]],
                ["appointment_date:day"], ["__count"], { order: "appointment_date:day asc" }).catch(() => []),
            count([["appointment_date", ">=", weekStart], ["appointment_date", "<=", weekEnd]]),
            count([["appointment_date", ">=", weekStart], ["appointment_date", "<=", weekEnd], ["state", "=", "done"]]),
            count([["appointment_date", ">=", today], ["state", "in", ["draft", "confirmed"]]]),
            count([["appointment_date", ">=", today]]),
            count([["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today]]),
            count([["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today], ["state", "=", "done"]]),
            count([["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today], ["state", "=", "cancelled"]]),
        ]);

        this.state.today = todayN;
        this.state.todayDelta = computeDelta(todayN, yesterdayN);
        this.state.todaySpark = sparkline(dailySeries(sparkGroups, daysAgoStr(13), today).values, 14);
        this.state.week = weekN;
        this.state.weekDonePct = ratio(weekDoneN, weekN);
        this.state.pending = pendingN;
        this.state.pendingPct = ratio(pendingN, futureN);
        this.state.completed30 = done30;
        this.state.completionPct = ratio(done30, total30 - cancelled30);
        this.state.cancelled30 = cancelled30;
        this.state.cancelPct = ratio(cancelled30, total30);
    }

    async _loadTrendCard() {
        this.state.trendLoading = true;
        try {
            const domain = this._range(this.state.trendPeriod);
            const [all, done] = await Promise.all([
                this.orm.formattedReadGroup("hospital.appointment", domain, ["appointment_date:day"], ["__count"],
                    { order: "appointment_date:day asc" }).catch(() => []),
                this.orm.formattedReadGroup("hospital.appointment", [...domain, ["state", "=", "done"]], ["appointment_date:day"], ["__count"],
                    { order: "appointment_date:day asc" }).catch(() => []),
            ]);
            const getDay = (g) => {
                const val = g && g["appointment_date:day"];
                return Array.isArray(val) ? val[0] : val;
            };
            const doneByDay = Object.fromEntries(done.map((g) => [getDay(g), g.__count]));
            this.state.trendLabels = all.map(getDay);
            this.state.trendTotal = all.map((g) => g.__count);
            this.state.trendDone = all.map((g) => doneByDay[getDay(g)] || 0);
        } finally {
            this.state.trendLoading = false;
        }
    }

    async _loadStatusCard() {
        this.state.statusLoading = true;
        try {
            const groups = await this.orm.formattedReadGroup("hospital.appointment", this._range(this.state.statusPeriod),
                ["state"], ["__count"]).catch(() => []);
            this.state.statusKeys = groups.map((g) => g.state);
            this.state.statusLabels = groups.map((g) => APPT_STATE_LABEL[g.state] || g.state);
            this.state.statusCounts = groups.map((g) => g.__count);
        } finally {
            this.state.statusLoading = false;
        }
    }

    async _loadTypeCard() {
        this.state.typeLoading = true;
        try {
            const groups = await this.orm.formattedReadGroup("hospital.appointment", this._range(this.state.typePeriod),
                ["appointment_type"], ["__count"], { order: "__count desc" }).catch(() => []);
            this.state.typeKeys = groups.map((g) => g.appointment_type);
            this.state.typeLabels = groups.map((g) => APPT_TYPE_LABEL[g.appointment_type] || g.appointment_type || _t("Other"));
            this.state.typeCounts = groups.map((g) => g.__count);
        } finally {
            this.state.typeLoading = false;
        }
    }

    async _loadHourCard() {
        this.state.hourLoading = true;
        try {
            // appointment_time is a float (hours) - no SQL bucketing, so read
            // just that field and bucket client-side.
            const rows = await this.orm.searchRead("hospital.appointment", this._range(this.state.hourPeriod),
                ["appointment_time"], { limit: 5000 }).catch(() => []);
            const buckets = HOURS.map(() => 0);
            for (const r of rows) {
                const h = Math.floor(r.appointment_time || 0);
                const idx = HOURS.indexOf(Math.min(Math.max(h, HOURS[0]), HOURS[HOURS.length - 1]));
                if (idx >= 0) buckets[idx] += 1;
            }
            this.state.hourCounts = buckets;
        } finally {
            this.state.hourLoading = false;
        }
    }

    async _loadWeekdayCard() {
        this.state.weekdayLoading = true;
        try {
            const groups = await this.orm.formattedReadGroup("hospital.appointment", this._range(this.state.weekdayPeriod),
                ["appointment_date:day"], ["__count"]).catch(() => []);
            const buckets = [0, 0, 0, 0, 0, 0, 0];
            for (const g of groups) {
                const raw = g["appointment_date:day"] && g["appointment_date:day"][0];
                if (!raw) continue;
                const [y, m, d] = String(raw).split(" ")[0].split("-").map(Number);
                buckets[new Date(y, m - 1, d).getDay()] += g.__count;
            }
            this.state.weekdayLabels = WEEKDAY_DISPLAY_ORDER.map((i) => WEEKDAY_SHORT[i]);
            this.state.weekdayCounts = WEEKDAY_DISPLAY_ORDER.map((i) => buckets[i]);
        } finally {
            this.state.weekdayLoading = false;
        }
    }

    async _loadPriorityCard() {
        this.state.priorityLoading = true;
        try {
            const groups = await this.orm.formattedReadGroup("hospital.appointment", this._range(this.state.priorityPeriod),
                ["priority"], ["__count"]).catch(() => []);
            this.state.priorityKeys = groups.map((g) => g.priority);
            this.state.priorityLabels = groups.map((g) => PRIORITY_LABEL[g.priority] || PRIORITY_LABEL["0"]);
            this.state.priorityCounts = groups.map((g) => g.__count);
        } finally {
            this.state.priorityLoading = false;
        }
    }

    async _loadTables() {
        const today = todayStr();
        const fields = ["name", "patient_id", "doctor_id", "appointment_date", "appointment_time", "appointment_type", "state", "priority"];
        const [todayAppts, upcoming] = await Promise.all([
            this.orm.searchRead("hospital.appointment", [["appointment_date", "=", today]], fields,
                { order: "appointment_time asc", limit: 12 }).catch(() => []),
            this.orm.searchRead("hospital.appointment",
                [["appointment_date", ">", today], ["appointment_date", "<=", shiftDateStr(today, 7)], ["state", "in", ["draft", "confirmed"]]],
                fields, { order: "appointment_date asc, appointment_time asc", limit: 10 }).catch(() => []),
        ]);
        this.state.todayAppts = todayAppts;
        this.state.upcoming = upcoming;

        // Doctor utilization over the fixed window: total vs completed.
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const groups = await this.orm.formattedReadGroup("hospital.appointment",
            [["appointment_date", ">=", fixedStart], ["appointment_date", "<=", today], ["doctor_id", "!=", false]],
            ["doctor_id", "state"], ["__count"]).catch(() => []);
        const per = new Map();
        for (const g of groups) {
            const [id, name] = g.doctor_id;
            if (!per.has(id)) per.set(id, { id, name, total: 0, done: 0, cancelled: 0 });
            const row = per.get(id);
            row.total += g.__count;
            if (g.state === "done") row.done += g.__count;
            if (g.state === "cancelled") row.cancelled += g.__count;
        }
        this.state.utilization = [...per.values()]
            .map((r) => ({ ...r, completion: ratio(r.done, r.total - r.cancelled) }))
            .sort((a, b) => b.total - a.total)
            .slice(0, 8);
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
        const today = todayStr();
        const fixedStart = daysAgoStr(FIXED_PERIOD_DAYS);
        const weekStart = weekStartStr();
        const list = [
            { id: "today", label: _t("Today"), value: s.today, domain: [["appointment_date", "=", today]], delta: s.todayDelta, spark: s.todaySpark,
              footer: trendText(s.todayDelta, _t("yesterday")), footerHint: _t("Bookings dated today, any status") },
            { id: "week", label: _t("This Week"), value: s.week, domain: [["appointment_date", ">=", weekStart], ["appointment_date", "<=", shiftDateStr(weekStart, 6)]],
              progress: s.weekDonePct, footer: _t("%s%% already completed", s.weekDonePct), footerHint: _t("Monday to Sunday of the current week") },
            { id: "pending", label: _t("Pending Upcoming"), value: s.pending, domain: [["appointment_date", ">=", today], ["state", "in", ["draft", "confirmed"]]],
              progress: s.pendingPct, footer: _t("%s%% of upcoming still open", s.pendingPct), footerHint: _t("Scheduled or confirmed, not yet started") },
            { id: "completion", label: _t("Completion Rate"), value: `${s.completionPct}%`, domain: [["appointment_date", ">=", fixedStart], ["state", "=", "done"]],
              progress: s.completionPct, footer: _t("%s completed in 30 days", s.completed30), footerHint: _t("Of non-cancelled appointments") },
            { id: "cancel", label: _t("Cancellation Rate"), value: `${s.cancelPct}%`, domain: [["appointment_date", ">=", fixedStart], ["state", "=", "cancelled"]],
              progress: s.cancelPct, footer: _t("%s cancelled in 30 days", s.cancelled30), footerHint: _t("Share of all appointments booked") },
        ];
        if (s.canReadOnline) {
            list.push({ id: "online", label: _t("Online Consultations"), value: s.onlineWeek, model: "hospital.online.consultation",
                domain: [["state", "in", ["scheduled", "in_progress"]], ["scheduled_datetime", ">=", `${today} 00:00:00`]],
                footer: _t("%s video calls today", s.onlineToday), footerHint: _t("Scheduled over the next 7 days") });
        }
        return list;
    }

    // ── Chart configs ─────────────────────────────────────────────────── //

    _hoverCursor(evt, els) {
        evt.native.target.style.cursor = els.length ? "pointer" : "default";
    }

    get trendChartConfig() {
        return {
            type: "line",
            data: {
                labels: this.state.trendLabels.map(formatDateLabel),
                datasets: [
                    { label: _t("All appointments"), data: [...this.state.trendTotal], borderColor: PALETTE.teal, backgroundColor: PALETTE.tealLt,
                      fill: true, tension: 0.4, pointRadius: 3, pointHoverRadius: 6, borderWidth: 2 },
                    { label: _t("Completed"), data: [...this.state.trendDone], borderColor: PALETTE.green, backgroundColor: "transparent",
                      fill: false, tension: 0.4, pointRadius: 2, pointHoverRadius: 5, borderWidth: 2, borderDash: [4, 3] },
                ],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom", labels: { usePointStyle: true, padding: 14, font: { size: 11 } } },
                    tooltip: { mode: "index", intersect: false },
                },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 }, grid: { color: CHART_GRID } },
                    x: { ticks: { maxTicksLimit: 14 }, grid: { display: false } },
                },
            },
        };
    }

    _doughnut(keys, labels, counts, colors, onKey) {
        const total = counts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: { labels: [...labels], datasets: [{ data: [...counts], backgroundColor: colors, borderWidth: 3, borderColor: "#fff", hoverOffset: 6 }] },
            options: {
                responsive: true, maintainAspectRatio: false, cutout: "65%",
                onClick: (evt, els) => { if (els.length) onKey(keys[els[0].index]); },
                onHover: (evt, els) => this._hoverCursor(evt, els),
                plugins: {
                    legend: { position: "bottom", labels: { padding: 14, usePointStyle: true, font: { size: 11 } } },
                    tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${ctx.raw} (${total ? Math.round(ctx.raw * 100 / total) : 0}%)` } },
                },
            },
        };
    }

    get statusChartConfig() {
        return this._doughnut(this.state.statusKeys, this.state.statusLabels, this.state.statusCounts,
            this.state.statusKeys.map((k) => APPT_STATE_COLOR[k] || PALETTE.secondary),
            (key) => key && this.openModel("hospital.appointment", [...this._range(this.state.statusPeriod), ["state", "=", key]]));
    }

    get priorityChartConfig() {
        return this._doughnut(this.state.priorityKeys, this.state.priorityLabels, this.state.priorityCounts,
            this.state.priorityKeys.map((k) => PRIORITY_COLOR[k] || PALETTE.secondary),
            (key) => this.openModel("hospital.appointment", [...this._range(this.state.priorityPeriod), ["priority", "=", key || "0"]]));
    }

    get typeChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.typeLabels],
                datasets: [{ label: _t("Appointments"), data: [...this.state.typeCounts], backgroundColor: PALETTE.chart4, borderRadius: 8, maxBarThickness: 44 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                onClick: (evt, els) => {
                    if (!els.length) return;
                    const key = this.state.typeKeys[els[0].index];
                    if (key) this.openModel("hospital.appointment", [...this._range(this.state.typePeriod), ["appointment_type", "=", key]]);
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

    get hourChartConfig() {
        return {
            type: "bar",
            data: {
                labels: HOURS.map((h) => `${String(h).padStart(2, "0")}:00`),
                datasets: [{ label: _t("Appointments"), data: [...this.state.hourCounts], backgroundColor: PALETTE.violet, borderRadius: 6, maxBarThickness: 28 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { callbacks: { title: (items) => `${items[0].label} – ${String(HOURS[items[0].dataIndex] + 1).padStart(2, "0")}:00` } } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: CHART_GRID } },
                    x: { grid: { display: false }, ticks: { font: { size: 10 } } },
                },
            },
        };
    }

    get weekdayChartConfig() {
        return {
            type: "radar",
            data: {
                labels: [...this.state.weekdayLabels],
                datasets: [{ label: _t("Appointments"), data: [...this.state.weekdayCounts], borderColor: PALETTE.indigo, backgroundColor: PALETTE.indigoLt,
                    pointBackgroundColor: PALETTE.indigo, pointRadius: 4, pointHoverRadius: 6, borderWidth: 2 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { callbacks: { label: (ctx) => _t("%s appointments", ctx.raw) } } },
                scales: { r: { beginAtZero: true, ticks: { precision: 0, showLabelBackdrop: false }, grid: { color: CHART_GRID }, pointLabels: { font: { size: 11 } } } },
            },
        };
    }

    // ── Helpers ───────────────────────────────────────────────────────── //

    openKpi(kpi) {
        this.openModel(kpi.model || "hospital.appointment", kpi.domain || [], kpi.label);
    }

    get cancelChartConfig() {
        return {
            type: "line",
            data: {
                labels: this.state.cancelLabels.map(formatDateLabel),
                datasets: [{ label: _t("Cancellations"), data: [...this.state.cancelCounts], borderColor: PALETTE.rose,
                    backgroundColor: "rgba(225,29,72,0.12)", fill: true, tension: 0.4, pointRadius: 2, pointHoverRadius: 5, borderWidth: 2 }],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { mode: "index", intersect: false } },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 }, grid: { color: CHART_GRID } },
                    x: { ticks: { maxTicksLimit: 12 }, grid: { display: false } },
                },
            },
        };
    }

    openDoctorAppointments(doctorId) {
        this.openModel("hospital.appointment",
            [["doctor_id", "=", doctorId], ["appointment_date", ">=", daysAgoStr(FIXED_PERIOD_DAYS)]], _t("Appointments, last 30 days"));
    }

    openCancelledAppointments() {
        this.openModel(
            "hospital.appointment",
            [...this._range(this.state.cancelPeriod), ["state", "=", "cancelled"]],
            _t("Cancelled Appointments")
        );
    }

    get cancelTotal() {
        return this.state.cancelCounts.reduce((a, b) => a + b, 0);
    }

    priorityLabel(p) {
        return PRIORITY_LABEL[p] || PRIORITY_LABEL["0"];
    }

    formatDate(raw) {
        return raw ? formatDateLabel(String(raw)) : "—";
    }
}

registry.category("actions").add("medico_hospital_management.AppointmentsDashboard", AppointmentsDashboard);
