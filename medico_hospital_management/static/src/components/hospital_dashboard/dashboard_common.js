/** @odoo-module **/

/**
 * Shared building blocks for every medico_hospital_management dashboard client
 * action (Overview, Patients, Doctors, Appointments): date helpers, the
 * dashboard palette + semantic colour maps, the Chart.js wrapper, the
 * per-card PeriodFilter, and HmsDashboardBase (services, navigation and
 * formatting helpers every dashboard needs). Extracted from the original
 * single-dashboard file so the family shares one implementation.
 */

import { Component, onMounted, onWillUnmount, onWillUpdateProps, signal, usePlugin, useProps, xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { formatCurrency } from "@web/core/currency";
import { user } from "@web/core/user";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────

// Window used for KPI tiles (Total Patients, Today's Appointments, Total
// Billed, ...) which have no per-card filter and always show a fixed range.
export const FIXED_PERIOD_DAYS = 30;

export const PERIOD_PRESETS = [
    { value: "7",   short: _t("7D"),  label: _t("Last 7 days") },
    { value: "30",  short: _t("30D"), label: _t("Last 30 days") },
    { value: "90",  short: _t("90D"), label: _t("Last 90 days") },
    { value: "365", short: _t("1Y"),  label: _t("Last 12 months") },
];

export function toISO(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

export function todayStr() {
    return toISO(new Date());
}

export function daysAgoStr(n) {
    const d = new Date();
    d.setDate(d.getDate() - n);
    return toISO(d);
}

export function monthStartStr() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
}

const { DateTime } = luxon;

/**
 * Format a JS Date in the user's language. Luxon's default locale and
 * numbering system are set by Odoo's localization service, so this follows
 * the user's language (incl. RTL ones) exactly like core date fields.
 */
export function formatLocalDate(date, options) {
    return DateTime.fromJSDate(date).toLocaleString(options);
}

/** A float hour (9.5 = 09:30) as a localized time, e.g. "9:30 AM". */
export function formatFloatTime(floatTime) {
    const h = Math.floor(floatTime);
    const m = Math.round((floatTime % 1) * 60);
    return DateTime.fromObject({ hour: h, minute: m }).toLocaleString(DateTime.TIME_SIMPLE);
}

/** Board pager range, e.g. "21–40 of 75". */
export function pagerRangeLabel(start, end, total) {
    // LRI…PDI keeps "21–40" in reading order inside right-to-left text.
    const range = `\u2066${start}–${end}\u2069`;
    return _t("%(range)s of %(total)s", { range, total });
}

// `raw` is a formattedReadGroup ":day" key, which comes back as either a
// plain date ("2026-01-05") or a datetime string ("2026-01-05 00:00:00")
// depending on the grouped field's type — strip any time part before
// parsing so both shapes format the same way.
export function formatDateLabel(raw) {
    const [datePart] = String(raw).split(" ");
    const [y, m, d] = datePart.split("-").map(Number);
    return formatLocalDate(new Date(y, m - 1, d), { month: "short", day: "numeric" });
}

export function shiftDateStr(dateStr, days) {
    const [y, m, d] = dateStr.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + days));
    return dt.toISOString().split("T")[0];
}

// Per-card filter state: each card owns one of these, independent of every
// other card's filter.
export function makeCardPeriod(days) {
    return {
        mode: "preset",       // "preset" | "custom"
        preset: String(days),
        from: daysAgoStr(days),
        to: todayStr(),
    };
}

// Resolves a card's period state to concrete start/end date strings for an
// ORM domain, recomputing "today" fresh each call so a preset (e.g. "Last 7
// days") always means the last 7 days as of now, not as of when the filter
// was first opened.
export function resolveCardRange(period) {
    const end = period.mode === "custom" ? period.to : todayStr();
    const start = period.mode === "custom" ? period.from : daysAgoStr(parseInt(period.preset, 10));
    return { start, end };
}

export function cardPeriodLabel(period) {
    if (period.mode === "custom") {
        return `${formatDateLabel(period.from)} – ${formatDateLabel(period.to)}`;
    }
    const found = PERIOD_PRESETS.find(p => p.value === period.preset);
    return found ? found.label : _t("Last %s days", period.preset);
}

// formattedReadGroup only returns days that have rows, so a series built
// straight from it has gaps (and a KPI sparkline with 1-2 data days turned
// into 1-2 giant blocks). These fill every day of [start, end].
export function dayKeyOf(groups) {
    const row = groups.find((g) => g && Object.keys(g).some((k) => k.endsWith(":day") || k.includes("appointment_date") || k.includes("date")));
    return row ? Object.keys(row).find((k) => k.endsWith(":day") || k.includes("appointment_date") || k.includes("date")) : null;
}

export function dailySeries(groups, start, end, agg = "__count", key = null) {
    key = key || dayKeyOf(groups) || "";
    const byDay = {};
    for (const g of groups) {
        const val = key ? g[key] : null;
        const raw = Array.isArray(val) ? val[0] : val;
        if (raw) byDay[String(raw).split(" ")[0]] = g;
    }
    const labels = [];
    const values = [];
    for (let d = start; d && end && d <= end && labels.length < 800; d = shiftDateStr(d, 1)) {
        labels.push(d);
        values.push(byDay[d] ? (byDay[d][agg] || 0) : 0);
    }
    return { labels, values };
}

/** Footer copy for a KPI card's trend line (shadcn section-card style). */
export function trendText(delta, period = _t("last period")) {
    if (!delta) return _t("No comparison available for %s", period);
    if (delta.direction === "flat") return _t("Flat compared to %s", period);
    return delta.direction === "up"
        ? _t("Up %s%% vs %s", delta.pct, period)
        : _t("Down %s%% vs %s", delta.pct, period);
}

// Buckets a daily-count series down to at most `maxBars` bars (averaging
// consecutive days into one bar) and normalizes heights to a 0-100 scale,
// with a small minimum so a zero-count bucket still renders a visible sliver.
export function sparkline(counts, maxBars = 12) {
    if (!counts.length) return [];
    let bars = counts;
    if (counts.length > maxBars) {
        const chunkSize = Math.ceil(counts.length / maxBars);
        bars = [];
        for (let i = 0; i < counts.length; i += chunkSize) {
            const chunk = counts.slice(i, i + chunkSize);
            bars.push(chunk.reduce((a, b) => a + b, 0) / chunk.length);
        }
    }
    const max = Math.max(...bars, 1);
    return bars.map(v => Math.max(10, Math.round((v / max) * 100)));
}

export function ratio(part, whole) {
    if (!whole) return 0;
    return Math.round((part / whole) * 100);
}

export function computeDelta(current, previous) {
    if (!previous) {
        if (!current) return null;
        return { pct: 100, direction: "up" };
    }
    const pct = Math.round(((current - previous) / previous) * 100);
    if (pct === 0) return { pct: 0, direction: "flat" };
    return { pct: Math.abs(pct), direction: pct > 0 ? "up" : "down" };
}

// Index-compatible with JS Date#getDay() (0 = Sunday .. 6 = Saturday).
export const WEEKDAY_SHORT = [_t("Sun"), _t("Mon"), _t("Tue"), _t("Wed"), _t("Thu"), _t("Fri"), _t("Sat")];
// Displayed Mon..Sun (a work week reads more naturally than starting on Sunday).
export const WEEKDAY_DISPLAY_ORDER = [1, 2, 3, 4, 5, 6, 0];

export const APPT_TYPE_LABEL = {
    opd: _t("OPD Consultation"),
    followup: _t("Follow-up"),
    emergency: _t("Emergency"),
    procedure: _t("Procedure"),
};

export const STATE_BADGE = {
    draft: "hms-badge-secondary",
    confirmed: "hms-badge-blue",
    in_progress: "hms-badge-amber",
    done: "hms-badge-green",
    cancelled: "hms-badge-rose",
};

// ── Hospital invoices (account.move) ──────────────────────────────────────
//
// Hospital bills are customer invoices carrying a hospital_billing_type.
// Boards and dashboards group them into four status buckets built on the
// native invoice state/payment_state; keep these in sync with
// HOSPITAL_STATUS_DOMAINS in models/account_move.py.
export const HOSPITAL_INVOICE_DOMAIN = [
    ["move_type", "=", "out_invoice"],
    ["hospital_billing_type", "!=", false],
];

export const INVOICE_BUCKETS = ["draft", "unpaid", "paid", "cancelled"];

export const INVOICE_BUCKET_DOMAIN = {
    draft: [["state", "=", "draft"]],
    unpaid: [["state", "=", "posted"], ["payment_state", "in", ["not_paid", "partial"]]],
    paid: [["state", "=", "posted"], ["payment_state", "in", ["paid", "in_payment"]]],
    cancelled: [["state", "=", "cancel"]],
};

export const INVOICE_BUCKET_LABEL = {
    draft: _t("Draft"),
    unpaid: _t("Unpaid"),
    paid: _t("Paid"),
    cancelled: _t("Cancelled"),
    reversed: _t("Reversed"),
};

export const INVOICE_BUCKET_BADGE = {
    draft: "hms-badge-secondary",
    unpaid: "hms-badge-amber",
    paid: "hms-badge-green",
    cancelled: "hms-badge-rose",
    reversed: "hms-badge-violet",
};

export const HOSPITAL_BILLING_TYPE_LABEL = {
    opd: _t("OPD"),
    ipd: _t("IPD"),
    pharmacy: _t("Pharmacy"),
    lab: _t("Laboratory"),
    other: _t("Other"),
};

/** Status bucket of one invoice ("reversed" for a credited posted invoice). */
export function invoiceBucket(state, paymentState) {
    if (state === "draft") return "draft";
    if (state === "cancel") return "cancelled";
    if (paymentState === "paid" || paymentState === "in_payment") return "paid";
    if (paymentState === "reversed") return "reversed";
    return "unpaid";
}

/**
 * Open a list of hospital invoices. account.move's default list view is the
 * journal-entry one, so this reuses the invoice views of a hospital invoice
 * window action and only swaps its domain and title.
 */
export async function openHospitalInvoices(actionService, domain, name, context = {}) {
    const base = await actionService.loadAction("medico_hospital_management.action_hospital_opd_billing");
    // Drop what ties it to that action (id/path for the URL, its title and
    // its OPD-specific empty-list help).
    const { id, xml_id, path, help, display_name, ...action } = base;
    return actionService.doAction({
        ...action,
        name: name || _t("Invoices"),
        domain: [...HOSPITAL_INVOICE_DOMAIN, ...(domain || [])],
        context: { default_move_type: "out_invoice", ...context },
        target: "current",
    });
}

export async function openHospitalDoctors(actionService, domain, name, context = {}) {
    const base = await actionService.loadAction("medico_hospital_management.action_hospital_doctor");
    const { id, xml_id, path, help, display_name, ...action } = base;
    const hasRole = (domain || []).some(
        (c) => Array.isArray(c) && (c[0] === "hospital_role" || c[0] === "!hospital_role")
    );
    const effectiveDomain = hasRole ? (domain || []) : [...DOCTOR_DOMAIN, ...(domain || [])];
    return actionService.doAction({
        ...action,
        name: name || _t("Doctors"),
        domain: effectiveDomain,
        context: { default_hospital_role: "doctor", ...context },
        target: "current",
    });
}

export const LAB_STATUS_LABEL = {
    normal: _t("Normal"),
    low: _t("Below Normal"),
    high: _t("Above Normal"),
    critical: _t("Critical"),
};

// Dashboard-only palette. Deliberately more saturated/varied than the rest
// of the module's restrained `.hms-ui` teal-accent system (see DESIGN.md's
// "Dashboard exception" note) — a data-viz surface earns a bolder,
// "Committed" color strategy the other screens don't.
export const PALETTE = {
    teal:   "#1A7A5E",
    tealLt: "rgba(26,122,94,0.12)",
    blue:   "#2563EB",
    blueLt: "rgba(37,99,235,0.12)",
    amber:  "#D97706",
    rose:   "#E11D48",
    violet: "#7C3AED",
    green:  "#16A34A",
    indigo: "#4F46E5",
    indigoLt: "rgba(79,70,229,0.15)",
    pink:   "#DB2777",
    cyan:   "#0891B2",
    orange: "#EA580C",
    secondary: "#94A3B8",
    chart4: ["#1A7A5E", "#2563EB", "#D97706", "#7C3AED"],
    // 8 distinct hues for wider categorical charts (e.g. blood groups).
    vivid8: ["#1A7A5E", "#2563EB", "#D97706", "#7C3AED", "#E11D48", "#16A34A", "#0891B2", "#DB2777"],
};

// Semantic colors — same meaning wherever a status appears (chart or badge).
export const INVOICE_BUCKET_COLOR = {
    draft: PALETTE.secondary,
    unpaid: PALETTE.amber,
    paid: PALETTE.green,
    cancelled: PALETTE.rose,
};

export const LAB_STATUS_COLOR = {
    normal: PALETTE.green,
    low: PALETTE.blue,
    high: PALETTE.amber,
    critical: PALETTE.rose,
};

// ─────────────────────────────────────────────────────────────────────────────
// ChartWidget — thin wrapper around a Chart.js canvas
// ─────────────────────────────────────────────────────────────────────────────

// Reads the dashboard's shadcn-style tokens off the DOM and pushes them
// into Chart.js' global defaults so axes, legends and tooltips match the
// surface they sit on (and follow dark mode) instead of Chart.js' greys.
function applyChartTheme(canvas) {
    const scope = canvas.closest(".o_hms_dashboard") || canvas;
    const cs = getComputedStyle(scope);
    const v = (name, fallback) => (cs.getPropertyValue(name) || "").trim() || fallback;
    Chart.defaults.color = v("--hd-muted-foreground", "#6b7280");
    Chart.defaults.borderColor = v("--hd-border", "rgba(0,0,0,.08)");
    Chart.defaults.font.family = v("--hd-font", "-apple-system, 'Segoe UI', system-ui, Arial, sans-serif");
    Chart.defaults.font.size = 12;
    Object.assign(Chart.defaults.plugins.tooltip, {
        backgroundColor: v("--hd-popover", "#ffffff"),
        titleColor: v("--hd-foreground", "#111111"),
        bodyColor: v("--hd-foreground", "#111111"),
        borderColor: v("--hd-border", "rgba(0,0,0,.1)"),
        borderWidth: 1,
        cornerRadius: 8,
        padding: 10,
        boxPadding: 4,
        usePointStyle: true,
        titleFont: { weight: "600" },
    });
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.legend.labels.boxHeight = 8;
}

export class ChartWidget extends Component {
    static template = xml`
        <div class="hms-chart-canvas-wrap">
            <canvas t-ref="this.canvasRef"/>
        </div>`;
    props = useProps(["config"]);

    setup() {
        this.canvasRef = signal.ref();
        this.chart = null;

        onMounted(() => {
            if (this.canvasRef()) {
                applyChartTheme(this.canvasRef());
                this.chart = new Chart(this.canvasRef(), this.props.config);
            }
        });

        // IMPORTANT: `config.data.labels`/`.datasets[].data` MUST be plain
        // arrays, never a live `this.state.xxx` reference. Chart.js installs
        // its own get/set instrumentation on whatever array it's handed to
        // auto-detect in-place mutations; handing it an OWL-reactive proxy
        // (or reusing the *same* array reference across two update() calls
        // for a dataset it thinks changed) makes that instrumentation loop
        // forever and hangs the tab — confirmed by pausing a stuck run in
        // the debugger, stack rooted in Chart.js's `observeTargetKey`/
        // `unlistenArrayEvents`. Every chart-config getter below spreads its
        // state arrays (`[...this.state.foo]`) specifically to avoid this.
        onWillUpdateProps((next) => {
            if (this.chart && next.config && next.config.data) {
                this.chart.data.labels   = next.config.data.labels;
                this.chart.data.datasets = next.config.data.datasets;
                this.chart.update("none");
            }
        });

        onWillUnmount(() => {
            this.chart?.destroy();
            this.chart = null;
        });
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// PeriodFilter — per-card period picker (presets + custom range), fully
// independent of every other card's own PeriodFilter instance.
//
// `period` is deliberately treated as two-way bound: the methods below
// mutate `this.props.period.*` directly rather than emitting change events.
// This works because the parent always passes a *nested* object living
// inside its own `proxy` state (e.g. `state.trendPeriod`), so the prop is the
// exact same reactive proxy as the parent's state — mutating it here updates
// the parent too. `onChange` is a separate callback because the parent must
// also re-run that one card's ORM query, which a plain reactive read can't
// trigger by itself.
// ─────────────────────────────────────────────────────────────────────────────

export class PeriodFilter extends Component {
    static template = "medico_hospital_management.PeriodFilter";
    props = useProps(["period", "onChange"]);
    static components = { Dropdown };

    setup() {
        this.dropdown = useDropdownState();
        this.notification = usePlugin(NotificationPlugin);
    }

    get presets() {
        return PERIOD_PRESETS;
    }

    get label() {
        return cardPeriodLabel(this.props.period);
    }

    isActivePreset(value) {
        return this.props.period.mode === "preset" && this.props.period.preset === value;
    }

    selectPreset(value) {
        this.props.period.mode = "preset";
        this.props.period.preset = value;
        this.dropdown.close();
        this.props.onChange();
    }

    onFromChange(ev) {
        this.props.period.from = ev.target.value;
    }

    onToChange(ev) {
        this.props.period.to = ev.target.value;
    }

    applyCustom() {
        const { from, to } = this.props.period;
        if (!from || !to || from > to) {
            this.notification.add(_t("Please select a valid date range."), { type: "warning" });
            return;
        }
        this.props.period.mode = "custom";
        this.dropdown.close();
        this.props.onChange();
    }
}

export const APPT_STATE_LABEL = {
    draft: _t("Scheduled"),
    confirmed: _t("Confirmed"),
    in_progress: _t("In Progress"),
    done: _t("Done"),
    cancelled: _t("Cancelled"),
};

// Semantic colours for appointment states (chart segments = badge colours).
export const APPT_STATE_COLOR = {
    draft: PALETTE.secondary,
    confirmed: PALETTE.blue,
    in_progress: PALETTE.amber,
    done: PALETTE.green,
    cancelled: PALETTE.rose,
};

// Titles for lists opened from a dashboard click. Odoo shows "Unnamed" in
// the breadcrumb when an act_window dict has no name, so openModel() falls
// back to these.
// Doctors are the employees holding the Doctor hospital role - there is
// no separate doctor model (see models/hr_employee.py).
export const DOCTOR_DOMAIN = [["hospital_role", "=", "doctor"]];

export const MODEL_LABEL = {
    "hospital.patient": _t("Patients"),
    "hr.employee": _t("Doctors"),
    "hospital.specialization": _t("Specializations"),
    "hospital.appointment": _t("Appointments"),
    "hospital.opd": _t("OPD Consultations"),
    "hospital.ipd": _t("IPD Admissions"),
    "hospital.ward": _t("Wards"),
    "hospital.bed": _t("Beds"),
    "hospital.prescription": _t("Prescriptions"),
    "hospital.lab.request": _t("Lab Requests"),
    "hospital.lab.result": _t("Lab Results"),
    "hospital.lab.test.type": _t("Lab Test Types"),
    "account.move": _t("Invoices"),
    "hospital.insurance.company": _t("Insurance Companies"),
    "hospital.online.consultation": _t("Online Consultations"),
};

// Neutral grid colour used by every chart's axes.
export const CHART_GRID = "rgba(127, 127, 127, 0.14)";

// ─────────────────────────────────────────────────────────────────────────────
// HmsDashboardBase — services + navigation/formatting shared by dashboards
// ─────────────────────────────────────────────────────────────────────────────

export class HmsDashboardBase extends Component {
    // ControlPanel is what portals the action's title into the navbar's
    // breadcrumb slot (Odoo 19 renders view titles there); without it a
    // client action leaves that slot empty and its own heading sits lower.
    static components = { ChartWidget, PeriodFilter, ControlPanel };

    /** Call from setup(): wires the services every dashboard uses. */
    setupServices() {
        this.orm          = useService("orm");
        this.action       = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);
    }

    // ── KPI cards (medico_hospital_management.DashboardKpis sub-template) ───────── //

    openKpi(kpi) {
        if (kpi.action) {
            this.action.doAction(kpi.action);
            return;
        }
        this.openModel(kpi.model, kpi.domain || [], kpi.label);
    }

    hasProgress(kpi) {
        return typeof kpi.progress === "number" && !Number.isNaN(kpi.progress);
    }

    hasSpark(kpi) {
        return Array.isArray(kpi.spark) && kpi.spark.length > 1;
    }

    trendIcon(delta) {
        if (!delta || delta.direction === "flat") return "remove";
        return delta.direction === "down" ? "arrow_downward" : "arrow_upward";
    }

    trendLabel(delta) {
        if (!delta) return "";
        if (delta.direction === "flat") return "0%";
        return `${delta.direction === "down" ? "−" : "+"}${delta.pct}%`;
    }

    // ── Navigation ───────────────────────────────────────────────────────── //

    openModel(model, domain, name) {
        if (model === "account.move") {
            // Hospital invoices open in the invoice list, not the journal
            // entries one; HOSPITAL_INVOICE_DOMAIN is added by the helper.
            return openHospitalInvoices(this.action, domain, name);
        }
        if (model === "hr.employee") {
            return openHospitalDoctors(this.action, domain, name);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: name || MODEL_LABEL[model] || model,
            res_model: model,
            views: [[false, "list"], [false, "form"]],
            domain: domain || [],
            target: "current",
        });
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

    // ── Formatting ───────────────────────────────────────────────────────── //

    formatTime(floatTime) {
        if (floatTime === undefined || floatTime === null || floatTime === false) return "—";
        const h = Math.floor(floatTime);
        const m = Math.round((floatTime % 1) * 60);
        return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    }

    formatCurrency(amount) {
        return formatCurrency(amount || 0, user.activeCompany.currency_id);
    }

    formatNumber(n) {
        return Number(n || 0).toLocaleString();
    }

    getApptTypeLabel(type) {
        return APPT_TYPE_LABEL[type] || type || "—";
    }

    getStateBadgeClass(state) {
        return STATE_BADGE[state] || "hms-badge-secondary";
    }

    getStateName(state) {
        return APPT_STATE_LABEL[state] || state;
    }
}
