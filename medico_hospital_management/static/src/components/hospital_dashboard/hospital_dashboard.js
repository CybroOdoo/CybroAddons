/** @odoo-module **/

/**
 * Overview dashboard (client action) - the hospital-wide operations view.
 * Sits alongside the Patients, Doctors and Appointments dashboards, which
 * all share dashboard_common.js (helpers, palette, ChartWidget,
 * PeriodFilter, HmsDashboardBase).
 *
 * Two kinds of data coexist here:
 *  - KPI tiles + snapshot widgets (patient/appointment counts, bed
 *    occupancy, today's schedule, ...) always show a fixed trailing
 *    30-day window (or "right now" for snapshots) and have no filter UI.
 *  - Chart cards each own an independent PeriodFilter and reload only
 *    themselves when their range changes — see "Data loading — per-card".
 */

import { proxy, onWillStart, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import {
    FIXED_PERIOD_DAYS,
    todayStr,
    daysAgoStr,
    monthStartStr,
    formatDateLabel,
    shiftDateStr,
    makeCardPeriod,
    resolveCardRange,
    sparkline,
    ratio,
    computeDelta,
    WEEKDAY_SHORT,
    WEEKDAY_DISPLAY_ORDER,
    APPT_TYPE_LABEL,
    HOSPITAL_INVOICE_DOMAIN,
    INVOICE_BUCKETS,
    INVOICE_BUCKET_LABEL,
    INVOICE_BUCKET_COLOR,
    LAB_STATUS_LABEL,
    PALETTE,
    LAB_STATUS_COLOR,
    dailySeries, trendText,
    HmsDashboardBase,
} from "./dashboard_common";
// ─────────────────────────────────────────────────────────────────────────────
// HospitalDashboard
// ─────────────────────────────────────────────────────────────────────────────

export class HospitalDashboard extends HmsDashboardBase {
    static template = "medico_hospital_management.HospitalDashboard";
    // Registered as an ir.actions.client tag below, so the action framework
    // always injects action/actionId/updateActionState/className — declaring
    // an exact-empty schema here would reject those as "unknown key" under
    // Owl's dev-mode prop validation (e.g. when loaded with ?debug=assets).
    props = useProps(standardActionServiceProps);

    setup() {
        this.setupServices();

        this.state = proxy({
            loading: true,      // one-time full-page overlay, only for the very first load
            refreshing: false,  // dims KPIs/tables while the manual refresh button reloads everything

            // Model ACL Read Permissions
            canReadPatient:      false,
            canReadAppointment:  false,
            canReadIpd:          false,
            canReadBed:          false,
            canReadWard:         false,
            canReadLab:          false,
            canReadBilling:      false,

            // KPIs (fixed 30-day window, no per-card filter)
            totalPatients:          0,
            todayAppointments:      0,
            todayDelta:             null,
            monthAppointments:      0,
            activeIPD:              0,
            availableBeds:          0,
            pendingLabs:            0,

            // KPI mini-visuals (sparkline bars or ring percentages)
            patientsSpark:   [],
            apptTodaySpark:  [],
            apptMonthSpark:  [],
            bedOccupancyPct: 0,
            bedAvailablePct: 0,
            labsPendingPct:  0,
            billedSpark:     [],
            collectedPct:    0,
            outstandingPct:  0,
            totalBilled: 0,
            collected:   0,
            outstanding: 0,
            billedDomain: [],
            paidDomain:   [],
            unpaidDomain: [],
            revenueDelta: null,

            // Ward stacked bar (snapshot, no filter)
            wardIds:       [],
            wardLabels:    [],
            wardOccupied:  [],
            wardAvailable: [],

            // Tables (snapshot, no filter)
            todayAppts: [],
            recentIPD:  [],
            upcomingAppts: [],
            recentOpd: [],
            canReadOnline: false,
            canReadOpd: false,
            canCreatePatient: false,
            canCreateAppointment: false,
            canCreateOnline: false,
            canCreateLab: false,
            canCreateBilling: false,
            onlineUpcoming: 0,
            onlineToday: 0,

            // ── Card: Appointment Trend ─────────────────────────────────
            trendPeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            trendLoading: false,
            trendLabels: [],
            trendCounts: [],

            // ── Card: By Type ────────────────────────────────────────────
            typePeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            typeLoading: false,
            typeLabels: [],
            typeKeys:   [],
            typeCounts: [],

            // ── Card: Doctor Workload ────────────────────────────────────
            doctorPeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            doctorLoading: false,
            doctorLabels: [],
            doctorCounts: [],

            // ── Card: Lab Result Status ──────────────────────────────────
            labStatusPeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            labStatusLoading: false,
            labStatusKeys:   [],
            labStatusLabels: [],
            labStatusCounts: [],

            // ── Card: Revenue Trend ──────────────────────────────────────
            revenuePeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            revenueLoading: false,
            revenueLabels: [],
            revenueAmounts: [],

            // ── Card: By Status (hospital invoices) ──────────────────────
            billingStatusPeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            billingStatusLoading: false,
            billingStateKeys:   [],
            billingStateLabels: [],
            billingStateCounts: [],
            billingStateDomains: {},

            // ── Card: Weekly Appointment Rhythm (radar) ──────────────────
            weekdayPeriod:  makeCardPeriod(FIXED_PERIOD_DAYS),
            weekdayLoading: false,
            weekdayLabels: [],
            weekdayCounts: [],

            // ── Card: Patients by Blood Group (polar area, snapshot) ─────
            bloodGroupKeys:   [],
            bloodGroupLabels: [],
            bloodGroupCounts: [],
        });

        onWillStart(async () => {
            try {
                const modelsToCheck = [
                    "hospital.patient",
                    "hospital.appointment",
                    "hospital.ipd",
                    "hospital.bed",
                    "hospital.ward",
                    "hospital.lab.request",
                    "account.move",
                ];

                const accessResults = await Promise.all(
                    modelsToCheck.map(model =>
                        user.checkAccessRight(model, "read").catch(() => false)
                    )
                );

                const [
                    canReadPatient,
                    canReadAppointment,
                    canReadIpd,
                    canReadBed,
                    canReadWard,
                    canReadLab,
                    canReadBilling,
                ] = accessResults;

                this.state.canReadPatient      = canReadPatient;
                this.state.canReadAppointment  = canReadAppointment;
                this.state.canReadIpd          = canReadIpd;
                this.state.canReadBed          = canReadBed;
                this.state.canReadWard         = canReadWard;
                this.state.canReadLab          = canReadLab;
                this.state.canReadBilling      = canReadBilling;

                [this.state.canReadOnline, this.state.canReadOpd] = await Promise.all([
                    user.checkAccessRight("hospital.online.consultation", "read").catch(() => false),
                    user.checkAccessRight("hospital.opd", "read").catch(() => false),
                ]);

                const createAccessResults = await Promise.all([
                    user.checkAccessRight("hospital.patient", "create").catch(() => false),
                    user.checkAccessRight("hospital.appointment", "create").catch(() => false),
                    user.checkAccessRight("hospital.online.consultation", "create").catch(() => false),
                    user.checkAccessRight("hospital.lab.request", "create").catch(() => false),
                    user.hasGroup("medico_hospital_management.group_hospital_billing")
                        .then(async (isB) => (isB || await user.hasGroup("medico_hospital_management.group_hospital_manager")) && await user.checkAccessRight("account.move", "create"))
                        .catch(() => false),
                ]);
                [
                    this.state.canCreatePatient,
                    this.state.canCreateAppointment,
                    this.state.canCreateOnline,
                    this.state.canCreateLab,
                    this.state.canCreateBilling,
                ] = createAccessResults;

                await loadBundle("web.chartjs_lib");
                await Promise.all([this._loadOverview(), this._loadExtras()]);

                const cardLoads = [];
                if (this.showAppointment) {
                    cardLoads.push(this._loadTrendCard(), this._loadTypeCard(), this._loadDoctorCard(), this._loadWeekdayCard());
                }
                if (this.showLab) {
                    cardLoads.push(this._loadLabStatusCard());
                }
                if (this.showBilling) {
                    cardLoads.push(this._loadRevenueCard(), this._loadBillingStatusCard());
                }
                await Promise.all(cardLoads);
            } finally {
                this.state.loading = false;
            }
        });
    }

    get showPatient() {
        return this.state.canReadPatient;
    }

    get showAppointment() {
        return this.state.canReadAppointment;
    }

    get showIpd() {
        return this.state.canReadIpd;
    }

    get showBedWard() {
        return this.state.canReadBed && this.state.canReadWard;
    }

    get showLab() {
        return this.state.canReadLab;
    }

    get showBilling() {
        return this.state.canReadBilling;
    }

    // ── Computed getters (chart configs) ──────────────────────────────────── //
    //
    // Each getter below spreads (`[...this.state.foo]`) every array handed
    // to Chart.js as `data:`/`labels:` — see the long comment in ChartWidget
    // above for why a raw reactive-state array must never be passed through.

    get trendChartConfig() {
        return {
            type: "line",
            data: {
                labels: this.state.trendLabels.map(formatDateLabel),
                datasets: [{
                    label: _t("Appointments"),
                    data: [...this.state.trendCounts],
                    borderColor: PALETTE.teal,
                    backgroundColor: PALETTE.tealLt,
                    fill: true,
                    tension: 0.4,
                    pointRadius: 3,
                    pointHoverRadius: 6,
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { mode: "index", intersect: false },
                },
                scales: {
                    y: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 }, grid: { color: "#EEF2F7" } },
                    x: { ticks: { maxTicksLimit: 14 }, grid: { display: false } },
                },
            },
        };
    }

    get typeChartConfig() {
        const total = this.state.typeCounts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: {
                labels: [...this.state.typeLabels],
                datasets: [{
                    data: [...this.state.typeCounts],
                    backgroundColor: PALETTE.chart4,
                    borderWidth: 3,
                    borderColor: "#fff",
                    hoverOffset: 6,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "65%",
                onClick: (evt, elements) => {
                    if (!elements.length) return;
                    const key = this.state.typeKeys[elements[0].index];
                    if (key) this.openModel("hospital.appointment", [["appointment_type", "=", key]]);
                },
                onHover: (evt, elements) => {
                    evt.native.target.style.cursor = elements.length ? "pointer" : "default";
                },
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { padding: 16, usePointStyle: true, font: { size: 11 } },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const pct = total ? Math.round(ctx.raw * 100 / total) : 0;
                                return `${ctx.label}: ${ctx.raw} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        };
    }

    get doctorChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.doctorLabels],
                datasets: [{
                    label: _t("Appointments"),
                    data: [...this.state.doctorCounts],
                    backgroundColor: PALETTE.blue,
                    borderRadius: 4,
                }],
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 }, grid: { color: "#EEF2F7" } },
                    y: { ticks: { font: { size: 11 } }, grid: { display: false } },
                },
            },
        };
    }

    get wardChartConfig() {
        return {
            type: "bar",
            data: {
                labels: [...this.state.wardLabels],
                datasets: [
                    {
                        label: _t("Occupied"),
                        data: [...this.state.wardOccupied],
                        backgroundColor: PALETTE.rose,
                        borderRadius: 4,
                        stack: "beds",
                    },
                    {
                        label: _t("Available"),
                        data: [...this.state.wardAvailable],
                        backgroundColor: PALETTE.teal,
                        borderRadius: 4,
                        stack: "beds",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                onClick: (evt, elements) => {
                    if (!elements.length) return;
                    const { index, datasetIndex } = elements[0];
                    const wardId = this.state.wardIds[index];
                    if (!wardId) return;
                    const bedState = datasetIndex === 0 ? "occupied" : "available";
                    this.openModel("hospital.bed", [["ward_id", "=", wardId], ["state", "=", bedState]]);
                },
                onHover: (evt, elements) => {
                    evt.native.target.style.cursor = elements.length ? "pointer" : "default";
                },
                plugins: {
                    legend: { position: "bottom", labels: { usePointStyle: true, font: { size: 11 } } },
                },
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#EEF2F7" } },
                },
            },
        };
    }

    get labStatusChartConfig() {
        const total = this.state.labStatusCounts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: {
                labels: [...this.state.labStatusLabels],
                datasets: [{
                    data: [...this.state.labStatusCounts],
                    backgroundColor: this.state.labStatusKeys.map((k) => LAB_STATUS_COLOR[k] || PALETTE.secondary),
                    borderWidth: 3,
                    borderColor: "#fff",
                    hoverOffset: 6,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "65%",
                onClick: (evt, elements) => {
                    if (!elements.length) return;
                    const key = this.state.labStatusKeys[elements[0].index];
                    if (key) this.openModel("hospital.lab.result", [["result_status", "=", key]]);
                },
                onHover: (evt, elements) => {
                    evt.native.target.style.cursor = elements.length ? "pointer" : "default";
                },
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { padding: 16, usePointStyle: true, font: { size: 11 } },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const pct = total ? Math.round(ctx.raw * 100 / total) : 0;
                                return `${ctx.label}: ${ctx.raw} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        };
    }

    get billingStateChartConfig() {
        const total = this.state.billingStateCounts.reduce((a, b) => a + b, 0);
        return {
            type: "doughnut",
            data: {
                labels: [...this.state.billingStateLabels],
                datasets: [{
                    data: [...this.state.billingStateCounts],
                    backgroundColor: this.state.billingStateKeys.map((k) => INVOICE_BUCKET_COLOR[k] || PALETTE.secondary),
                    borderWidth: 3,
                    borderColor: "#fff",
                    hoverOffset: 6,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "65%",
                onClick: (evt, elements) => {
                    if (!elements.length) return;
                    const key = this.state.billingStateKeys[elements[0].index];
                    const domain = key && this.state.billingStateDomains[key];
                    if (domain) this.openModel("account.move", domain, INVOICE_BUCKET_LABEL[key]);
                },
                onHover: (evt, elements) => {
                    evt.native.target.style.cursor = elements.length ? "pointer" : "default";
                },
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { padding: 16, usePointStyle: true, font: { size: 11 } },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const pct = total ? Math.round(ctx.raw * 100 / total) : 0;
                                return `${ctx.label}: ${ctx.raw} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        };
    }

    get revenueChartConfig() {
        return {
            type: "line",
            data: {
                labels: this.state.revenueLabels.map(formatDateLabel),
                datasets: [{
                    label: _t("Revenue"),
                    data: [...this.state.revenueAmounts],
                    borderColor: PALETTE.violet,
                    backgroundColor: "rgba(124,58,237,0.12)",
                    fill: true,
                    tension: 0.4,
                    pointRadius: 3,
                    pointHoverRadius: 6,
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        mode: "index",
                        intersect: false,
                        callbacks: {
                            label: (ctx) => this.formatCurrency(ctx.raw),
                        },
                    },
                },
                scales: {
                    y: { beginAtZero: true, grid: { color: "#EEF2F7" }, ticks: { callback: (v) => this.formatCurrency(v) } },
                    x: { ticks: { maxTicksLimit: 14 }, grid: { display: false } },
                },
            },
        };
    }

    get weekdayChartConfig() {
        return {
            type: "radar",
            data: {
                labels: [...this.state.weekdayLabels],
                datasets: [{
                    label: _t("Appointments"),
                    data: [...this.state.weekdayCounts],
                    borderColor: PALETTE.indigo,
                    backgroundColor: PALETTE.indigoLt,
                    pointBackgroundColor: PALETTE.indigo,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: (ctx) => _t("%s appointments", ctx.raw) } },
                },
                scales: {
                    r: {
                        beginAtZero: true,
                        ticks: { precision: 0, showLabelBackdrop: false },
                        grid: { color: "#EEF2F7" },
                        pointLabels: { font: { size: 11 } },
                    },
                },
            },
        };
    }

    get bloodGroupChartConfig() {
        const total = this.state.bloodGroupCounts.reduce((a, b) => a + b, 0);
        return {
            type: "polarArea",
            data: {
                labels: [...this.state.bloodGroupLabels],
                datasets: [{
                    data: [...this.state.bloodGroupCounts],
                    backgroundColor: PALETTE.vivid8.map((c) => `${c}CC`),
                    borderColor: "#fff",
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                onClick: (evt, elements) => {
                    if (!elements.length) return;
                    const key = this.state.bloodGroupKeys[elements[0].index];
                    if (key) this.openModel("hospital.patient", [["blood_group", "=", key]]);
                },
                onHover: (evt, elements) => {
                    evt.native.target.style.cursor = elements.length ? "pointer" : "default";
                },
                scales: {
                    r: { ticks: { display: false }, grid: { color: "#EEF2F7" } },
                },
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { padding: 14, usePointStyle: true, font: { size: 11 } },
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const pct = total ? Math.round(ctx.raw * 100 / total) : 0;
                                return `${ctx.label}: ${ctx.raw} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        };
    }

    get kpis() {
        const s = this.state;
        const list = [];
        if (this.showPatient) {
            list.push({
                id: "patients", label: _t("Total Patients"), value: this.formatNumber(s.totalPatients),
                model: "hospital.patient", spark: s.patientsSpark,
                footer: _t("Registrations, last 30 days"), footerHint: _t("Active patient records"),
            });
        }
        if (this.showAppointment) {
            list.push({
                id: "today", label: _t("Today's Appointments"), value: s.todayAppointments,
                model: "hospital.appointment", domain: [["appointment_date", "=", todayStr()]],
                delta: s.todayDelta, spark: s.apptTodaySpark,
                footer: trendText(s.todayDelta, _t("yesterday")), footerHint: _t("Bookings dated today, all statuses"),
            });
            list.push({
                id: "month", label: _t("Appointments This Month"), value: s.monthAppointments,
                model: "hospital.appointment", domain: [["appointment_date", ">=", monthStartStr()]],
                spark: s.apptMonthSpark,
                footer: _t("Month to date"), footerHint: _t("Daily volume over the last 30 days"),
            });
        }
        if (this.showIpd) {
            list.push({
                id: "ipd", label: _t("Active IPD Admissions"), value: s.activeIPD,
                model: "hospital.ipd", domain: [["state", "=", "admitted"]],
                progress: s.bedOccupancyPct,
                footer: _t("%s%% bed occupancy", s.bedOccupancyPct), footerHint: _t("Occupied share of all configured beds"),
            });
        }
        if (this.showBedWard) {
            list.push({
                id: "beds", label: _t("Available Beds"), value: s.availableBeds,
                model: "hospital.bed", domain: [["state", "=", "available"]],
                progress: s.bedAvailablePct,
                footer: _t("%s%% of beds free", s.bedAvailablePct), footerHint: _t("Ready for a new admission right now"),
            });
        }
        if (this.showLab) {
            list.push({
                id: "labs", label: _t("Pending Lab Tests"), value: s.pendingLabs,
                model: "hospital.lab.request", domain: [["state", "in", ["draft", "requested", "sample_collected", "in_progress"]]],
                progress: s.labsPendingPct,
                footer: _t("%s%% of all requests", s.labsPendingPct), footerHint: _t("Awaiting sample, processing or results"),
            });
        }
        if (s.canReadOnline) {
            list.push({
                id: "online", label: _t("Online Consultations"), value: s.onlineUpcoming,
                model: "hospital.online.consultation",
                domain: [["state", "in", ["scheduled", "in_progress"]], ["scheduled_datetime", ">=", `${todayStr()} 00:00:00`]],
                footer: _t("%s scheduled today", s.onlineToday), footerHint: _t("Upcoming video consultations"),
            });
        }
        return list;
    }

    get financialKpis() {
        if (!this.showBilling) return [];
        const s = this.state;
        return [
            {
                id: "billed", label: _t("Total Billed (30 days)"), value: this.formatCurrency(s.totalBilled), money: true,
                model: "account.move", domain: s.billedDomain, delta: s.revenueDelta, spark: s.billedSpark,
                footer: trendText(s.revenueDelta, _t("the previous 30 days")), footerHint: _t("Confirmed invoices, excluding cancelled and reversed ones"),
            },
            {
                id: "collected", label: _t("Collected"), value: this.formatCurrency(s.collected), money: true,
                model: "account.move", domain: s.paidDomain, progress: s.collectedPct,
                footer: _t("%s%% of billed amount paid", s.collectedPct), footerHint: _t("Payments received on these invoices"),
            },
            {
                id: "outstanding", label: _t("Outstanding"), value: this.formatCurrency(s.outstanding), money: true,
                model: "account.move", domain: s.unpaidDomain, progress: s.outstandingPct,
                footer: _t("%s%% still to collect", s.outstandingPct), footerHint: _t("Amount due on confirmed invoices"),
            },
        ];
    }

    // ── Data loading — overview (fixed 30-day window, KPIs + snapshots) ───── //

    /**
     * Loads every KPI tile and snapshot widget in one batch for models
     * the user has permission to read.
     */
    async _loadOverview() {
        try {
            const today       = todayStr();
            const yesterday   = daysAgoStr(1);
            const monthStart  = monthStartStr();
            const fixedStart  = daysAgoStr(FIXED_PERIOD_DAYS);
            const fixedEnd    = today;
            const prevFixedEnd   = shiftDateStr(fixedStart, -1);
            const prevFixedStart = shiftDateStr(prevFixedEnd, -(FIXED_PERIOD_DAYS - 1));

            const pPatientCount = this.showPatient
                ? this.orm.searchCount("hospital.patient", [["active", "=", true]]).catch(() => 0)
                : Promise.resolve(0);

            const pTodayApptCount = this.showAppointment
                ? this.orm.searchCount("hospital.appointment", [["appointment_date", "=", today]]).catch(() => 0)
                : Promise.resolve(0);

            const pYesterdayApptCount = this.showAppointment
                ? this.orm.searchCount("hospital.appointment", [["appointment_date", "=", yesterday]]).catch(() => 0)
                : Promise.resolve(0);

            const pMonthApptCount = this.showAppointment
                ? this.orm.searchCount("hospital.appointment", [["appointment_date", ">=", monthStart]]).catch(() => 0)
                : Promise.resolve(0);

            const pActiveIPD = this.showIpd
                ? this.orm.searchCount("hospital.ipd", [["state", "=", "admitted"]]).catch(() => 0)
                : Promise.resolve(0);

            const pAvailBeds = this.showBedWard
                ? this.orm.searchCount("hospital.bed", [["state", "=", "available"]]).catch(() => 0)
                : Promise.resolve(0);

            const pPendingLabs = this.showLab
                ? this.orm.searchCount("hospital.lab.request", [
                    ["state", "in", ["draft", "requested", "sample_collected", "in_progress"]],
                ]).catch(() => 0)
                : Promise.resolve(0);

            const pTotalLabs = this.showLab
                ? this.orm.searchCount("hospital.lab.request", []).catch(() => 0)
                : Promise.resolve(0);

            const pApptFixedGroups = this.showAppointment
                ? this.orm.formattedReadGroup(
                    "hospital.appointment",
                    [["appointment_date", ">=", fixedStart], ["appointment_date", "<=", fixedEnd]],
                    ["appointment_date:day"],
                    ["__count"],
                    { order: "appointment_date:day asc" }
                ).catch(() => [])
                : Promise.resolve([]);

            const pPatientTrendGroups = this.showPatient
                ? this.orm.formattedReadGroup(
                    "hospital.patient",
                    [["create_date", ">=", fixedStart], ["create_date", "<=", `${fixedEnd} 23:59:59`]],
                    ["create_date:day"],
                    ["__count"],
                    { order: "create_date:day asc" }
                ).catch(() => [])
                : Promise.resolve([]);

            const pWardTotalGroups = this.showBedWard
                ? this.orm.formattedReadGroup(
                    "hospital.bed", [],
                    ["ward_id"],
                    ["__count"]
                ).catch(() => [])
                : Promise.resolve([]);

            const pWardOccGroups = this.showBedWard
                ? this.orm.formattedReadGroup(
                    "hospital.bed", [["state", "=", "occupied"]],
                    ["ward_id"],
                    ["__count"]
                ).catch(() => [])
                : Promise.resolve([]);

            const pBloodGroupGroups = this.showPatient
                ? this.orm.formattedReadGroup(
                    "hospital.patient",
                    [["blood_group", "!=", false]],
                    ["blood_group"],
                    ["__count"],
                    { order: "blood_group" }
                ).catch(() => [])
                : Promise.resolve([]);

            const fixedDateDomain = [["date", ">=", fixedStart], ["date", "<=", fixedEnd]];

            const pBillingStatsFixed = this.showBilling
                ? this._invoiceStats(fixedDateDomain)
                : Promise.resolve(null);

            const pRevenueFixedGroups = this.showBilling
                ? this._revenueByDay(fixedStart, fixedEnd)
                : Promise.resolve([]);

            const pPrevBillingStats = this.showBilling
                ? this._invoiceStats([["date", ">=", prevFixedStart], ["date", "<=", prevFixedEnd]])
                : Promise.resolve(null);

            const pTodayApptList = this.showAppointment
                ? this.orm.searchRead(
                    "hospital.appointment",
                    [["appointment_date", "=", today]],
                    ["name", "patient_id", "doctor_id", "appointment_time", "state", "appointment_type"],
                    { order: "appointment_time asc", limit: 15 }
                ).catch(() => [])
                : Promise.resolve([]);

            const pRecentIPDList = this.showIpd
                ? this.orm.searchRead(
                    "hospital.ipd",
                    [["state", "=", "admitted"]],
                    ["name", "patient_id", "ward_id", "bed_id", "admission_date", "doctor_id"],
                    { order: "admission_date desc", limit: 10 }
                ).catch(() => [])
                : Promise.resolve([]);

            const [
                totalPatients,
                todayCount,
                yesterdayCount,
                monthCount,
                activeIPD,
                availBeds,
                pendingLabs,
                totalLabRequests,
                apptFixedGroups,
                patientTrendGroups,
                wardTotalGroups,
                wardOccGroups,
                bloodGroupGroups,
                billingStatsFixed,
                revenueFixedGroups,
                prevBillingStats,
                todayApptList,
                recentIPDList,
            ] = await Promise.all([
                pPatientCount,
                pTodayApptCount,
                pYesterdayApptCount,
                pMonthApptCount,
                pActiveIPD,
                pAvailBeds,
                pPendingLabs,
                pTotalLabs,
                pApptFixedGroups,
                pPatientTrendGroups,
                pWardTotalGroups,
                pWardOccGroups,
                pBloodGroupGroups,
                pBillingStatsFixed,
                pRevenueFixedGroups,
                pPrevBillingStats,
                pTodayApptList,
                pRecentIPDList,
            ]);

            // KPIs
            this.state.totalPatients     = totalPatients;
            this.state.todayAppointments = todayCount;
            this.state.todayDelta        = computeDelta(todayCount, yesterdayCount);
            this.state.monthAppointments = monthCount;
            this.state.activeIPD         = activeIPD;
            this.state.availableBeds     = availBeds;
            this.state.pendingLabs       = pendingLabs;

            // KPI mini-visuals
            const apptDaily = dailySeries(apptFixedGroups, fixedStart, fixedEnd).values;
            this.state.apptTodaySpark = sparkline(apptDaily.slice(-14), 14);
            this.state.apptMonthSpark = sparkline(apptDaily, 15);
            this.state.patientsSpark  = sparkline(dailySeries(patientTrendGroups, fixedStart, fixedEnd).values, 15);

            // Ward occupancy
            const occMap = Object.fromEntries(
                wardOccGroups.filter(r => r["ward_id"]).map(r => [r["ward_id"][0], r.__count])
            );
            const wards = wardTotalGroups.filter(r => r["ward_id"]);
            this.state.wardIds       = wards.map(r => r["ward_id"][0]);
            this.state.wardLabels    = wards.map(r => r["ward_id"][1]);
            this.state.wardOccupied  = wards.map(r => occMap[r["ward_id"][0]] || 0);
            this.state.wardAvailable = wards.map(r => r.__count - (occMap[r["ward_id"][0]] || 0));

            const totalBeds = this.state.wardOccupied.reduce((a, b) => a + b, 0)
                + this.state.wardAvailable.reduce((a, b) => a + b, 0);
            this.state.bedOccupancyPct = ratio(this.state.wardOccupied.reduce((a, b) => a + b, 0), totalBeds);
            this.state.bedAvailablePct = 100 - this.state.bedOccupancyPct;
            this.state.labsPendingPct  = ratio(pendingLabs, totalLabRequests);

            // Patients by blood group (snapshot, no filter - same as ward)
            const bgRows = bloodGroupGroups.filter(r => r["blood_group"]);
            this.state.bloodGroupKeys   = bgRows.map(r => r["blood_group"]);
            this.state.bloodGroupLabels = bgRows.map(r => r["blood_group"]);
            this.state.bloodGroupCounts = bgRows.map(r => r.__count);

            // Financial KPIs (confirmed hospital invoices dated in the window)
            const totalBilled = billingStatsFixed ? billingStatsFixed.billed : 0;
            const collected   = billingStatsFixed ? billingStatsFixed.collected : 0;
            this.state.totalBilled    = totalBilled;
            this.state.collected      = collected;
            this.state.outstanding    = billingStatsFixed ? billingStatsFixed.outstanding : 0;
            this.state.collectedPct   = ratio(collected, totalBilled);
            this.state.outstandingPct = ratio(this.state.outstanding, totalBilled);
            this.state.billedDomain   = [...fixedDateDomain, ["state", "=", "posted"], ["payment_state", "!=", "reversed"]];
            this.state.paidDomain     = billingStatsFixed ? billingStatsFixed.domains.paid : [];
            this.state.unpaidDomain   = billingStatsFixed ? billingStatsFixed.domains.unpaid : [];

            const prevRevenue = prevBillingStats ? prevBillingStats.billed : 0;
            this.state.revenueDelta = computeDelta(totalBilled, prevRevenue);
            this.state.billedSpark  = sparkline(dailySeries(revenueFixedGroups, fixedStart, fixedEnd, "amount_total_signed:sum", "date:day").values, 15);

            // Tables
            this.state.todayAppts = todayApptList;
            this.state.recentIPD  = recentIPDList;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load dashboard data."), { type: "danger" });
        }
    }

    // ── Data loading — extras (upcoming schedule, recent consults, online) ─── //

    async _loadExtras() {
        const today = todayStr();
        const weekAhead = shiftDateStr(today, 7);
        const [upcoming, recentOpd, onlineUpcoming, onlineToday] = await Promise.all([
            this.showAppointment
                ? this.orm.searchRead("hospital.appointment",
                    [["appointment_date", ">", today], ["appointment_date", "<=", weekAhead], ["state", "in", ["draft", "confirmed"]]],
                    ["name", "patient_id", "doctor_id", "appointment_date", "appointment_time", "appointment_type", "state"],
                    { order: "appointment_date asc, appointment_time asc", limit: 8 }).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadOpd
                ? this.orm.searchRead("hospital.opd", [],
                    ["name", "patient_id", "doctor_id", "date", "diagnosis", "state"],
                    { order: "date desc, id desc", limit: 8 }).catch(() => [])
                : Promise.resolve([]),
            this.state.canReadOnline
                ? this.orm.searchCount("hospital.online.consultation",
                    [["state", "in", ["scheduled", "in_progress"]], ["scheduled_datetime", ">=", `${today} 00:00:00`]]).catch(() => 0)
                : Promise.resolve(0),
            this.state.canReadOnline
                ? this.orm.searchCount("hospital.online.consultation",
                    [["scheduled_datetime", ">=", `${today} 00:00:00`], ["scheduled_datetime", "<=", `${today} 23:59:59`], ["state", "!=", "cancelled"]]).catch(() => 0)
                : Promise.resolve(0),
        ]);
        this.state.upcomingAppts = upcoming;
        this.state.recentOpd = recentOpd;
        this.state.onlineUpcoming = onlineUpcoming;
        this.state.onlineToday = onlineToday;
    }

    get quickActions() {
        const list = [];
        if (this.state.canCreatePatient) list.push({ id: "patient", label: _t("New Patient"), icon: "person_add", model: "hospital.patient" });
        if (this.state.canCreateAppointment) list.push({ id: "book", label: _t("Book Appointment"), icon: "calendar_add_on", xmlid: "medico_hospital_management.action_appointment_booking" });
        if (this.state.canCreateOnline) list.push({ id: "online", label: _t("Online Consultation"), icon: "videocam", model: "hospital.online.consultation" });
        if (this.state.canCreateLab) list.push({ id: "lab", label: _t("Lab Request"), icon: "science", model: "hospital.lab.request" });
        if (this.state.canCreateBilling) list.push({
            id: "bill", label: _t("New Invoice"), icon: "article", model: "account.move",
            context: { default_move_type: "out_invoice", default_hospital_billing_type: "opd" },
        });
        return list;
    }

    runQuickAction(qa) {
        if (qa.xmlid) {
            this.action.doAction(qa.xmlid);
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window", res_model: qa.model, views: [[false, "form"]],
            context: qa.context || {}, target: "current",
        });
    }

    formatDate(raw) {
        return raw ? formatDateLabel(String(raw)) : "—";
    }

    opdStateLabel(state) {
        return { draft: _t("Draft"), in_progress: _t("In Progress"), done: _t("Completed"), cancelled: _t("Cancelled") }[state] || state;
    }

    opdStateBadge(state) {
        return { draft: "hms-badge-secondary", in_progress: "hms-badge-amber", done: "hms-badge-green", cancelled: "hms-badge-rose" }[state] || "hms-badge-secondary";
    }

    // ── Data loading — per-card (each independent of the others) ──────────── //

    async _loadTrendCard() {
        if (!this.showAppointment) return;
        this.state.trendLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.trendPeriod);
            const groups = await this.orm.formattedReadGroup(
                "hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end]],
                ["appointment_date:day"],
                ["__count"],
                { order: "appointment_date:day asc" }
            ).catch(() => []);
            this.state.trendLabels = groups.map(r => r["appointment_date:day"][0]);
            this.state.trendCounts = groups.map(r => r.__count);
        } finally {
            this.state.trendLoading = false;
        }
    }

    async _loadTypeCard() {
        if (!this.showAppointment) return;
        this.state.typeLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.typePeriod);
            const groups = await this.orm.formattedReadGroup(
                "hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end]],
                ["appointment_type"],
                ["__count"]
            ).catch(() => []);
            this.state.typeKeys   = groups.map(r => r["appointment_type"]);
            this.state.typeLabels = groups.map(r => APPT_TYPE_LABEL[r["appointment_type"]] || r["appointment_type"] || _t("Other"));
            this.state.typeCounts = groups.map(r => r.__count);
        } finally {
            this.state.typeLoading = false;
        }
    }

    async _loadDoctorCard() {
        if (!this.showAppointment) return;
        this.state.doctorLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.doctorPeriod);
            const groups = await this.orm.formattedReadGroup(
                "hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end]],
                ["doctor_id"],
                ["__count"],
                { order: "__count desc", limit: 8 }
            ).catch(() => []);
            const docs = groups.filter(r => r["doctor_id"]);
            this.state.doctorLabels = docs.map(r => r["doctor_id"][1]);
            this.state.doctorCounts = docs.map(r => r.__count);
        } finally {
            this.state.doctorLoading = false;
        }
    }

    async _loadLabStatusCard() {
        if (!this.showLab) return;
        this.state.labStatusLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.labStatusPeriod);
            const groups = await this.orm.formattedReadGroup(
                "hospital.lab.result",
                [["request_id.date", ">=", start], ["request_id.date", "<=", end]],
                ["result_status"],
                ["__count"]
            ).catch(() => []);
            const labStatusOrder = ["critical", "high", "low", "normal"];
            const rows = groups
                .filter(r => r["result_status"])
                .sort((a, b) => labStatusOrder.indexOf(a["result_status"]) - labStatusOrder.indexOf(b["result_status"]));
            this.state.labStatusKeys   = rows.map(r => r["result_status"]);
            this.state.labStatusLabels = rows.map(r => LAB_STATUS_LABEL[r["result_status"]] || r["result_status"]);
            this.state.labStatusCounts = rows.map(r => r.__count);
        } finally {
            this.state.labStatusLoading = false;
        }
    }

    /** hospital_board_stats over the hospital invoices matching `domain`
     *  (null when they cannot be read). */
    _invoiceStats(domain) {
        return this.orm.call("account.move", "hospital_board_stats", [], { domain }).catch(() => null);
    }

    /** Daily billed amount: confirmed, non-reversed hospital invoices. */
    _revenueByDay(start, end) {
        return this.orm.formattedReadGroup(
            "account.move",
            [
                ...HOSPITAL_INVOICE_DOMAIN,
                ["state", "=", "posted"],
                ["payment_state", "!=", "reversed"],
                ["date", ">=", start],
                ["date", "<=", end],
            ],
            ["date:day"],
            ["amount_total_signed:sum"],
            { order: "date:day asc" }
        ).catch(() => []);
    }

    async _loadRevenueCard() {
        if (!this.showBilling) return;
        this.state.revenueLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.revenuePeriod);
            const groups = await this._revenueByDay(start, end);
            this.state.revenueLabels  = groups.map(r => r["date:day"][0]);
            this.state.revenueAmounts = groups.map(r => r["amount_total_signed:sum"] || 0);
        } finally {
            this.state.revenueLoading = false;
        }
    }

    async _loadBillingStatusCard() {
        if (!this.showBilling) return;
        this.state.billingStatusLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.billingStatusPeriod);
            const stats = await this._invoiceStats([["date", ">=", start], ["date", "<=", end]]);
            const keys = stats ? INVOICE_BUCKETS.filter(k => stats.buckets[k].count) : [];
            this.state.billingStateKeys    = keys;
            this.state.billingStateLabels  = keys.map(k => INVOICE_BUCKET_LABEL[k]);
            this.state.billingStateCounts  = keys.map(k => stats.buckets[k].count);
            this.state.billingStateDomains = stats ? stats.domains : {};
        } finally {
            this.state.billingStatusLoading = false;
        }
    }

    /**
     * Buckets the period's appointments by weekday (client-side - Odoo's
     * groupby has no "day of week" granularity, only calendar day/week/
     * month/etc.), reusing the same day-level formattedReadGroup shape as
     * the Trend card rather than fetching raw per-record dates.
     */
    async _loadWeekdayCard() {
        if (!this.showAppointment) return;
        this.state.weekdayLoading = true;
        try {
            const { start, end } = resolveCardRange(this.state.weekdayPeriod);
            const groups = await this.orm.formattedReadGroup(
                "hospital.appointment",
                [["appointment_date", ">=", start], ["appointment_date", "<=", end]],
                ["appointment_date:day"],
                ["__count"]
            ).catch(() => []);
            const buckets = [0, 0, 0, 0, 0, 0, 0];
            for (const r of groups) {
                const raw = r["appointment_date:day"] && r["appointment_date:day"][0];
                if (!raw) continue;
                const [datePart] = String(raw).split(" ");
                const [y, m, d] = datePart.split("-").map(Number);
                buckets[new Date(y, m - 1, d).getDay()] += r.__count;
            }
            this.state.weekdayLabels = WEEKDAY_DISPLAY_ORDER.map(i => WEEKDAY_SHORT[i]);
            this.state.weekdayCounts = WEEKDAY_DISPLAY_ORDER.map(i => buckets[i]);
        } finally {
            this.state.weekdayLoading = false;
        }
    }

    async refresh() {
        this.state.refreshing = true;
        try {
            const tasks = [this._loadOverview(), this._loadExtras()];
            if (this.showAppointment) {
                tasks.push(this._loadTrendCard(), this._loadTypeCard(), this._loadDoctorCard(), this._loadWeekdayCard());
            }
            if (this.showLab) {
                tasks.push(this._loadLabStatusCard());
            }
            if (this.showBilling) {
                tasks.push(this._loadRevenueCard(), this._loadBillingStatusCard());
            }
            await Promise.all(tasks);
        } finally {
            this.state.refreshing = false;
        }
    }
}

registry.category("actions").add("medico_hospital_management.HospitalDashboard", HospitalDashboard);
