import { Component, onWillStart, proxy } from "@odoo/owl";
import { formatCurrency } from "@web/core/currency";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const { DateTime } = luxon;

/**
 * Freight performance dashboard.
 *
 * Question: is freight profitable and on time this period, and what needs me?
 * Numbers (KPI strip, each drives the main chart): revenue, margin (with %),
 * loads delivered, on time vs the 90% goal, average per load; each against the
 * same number of days into the previous period.
 * Problems, each with its action, in "Needs attention":
 *   late loads (ETA passed)            -> open the late list
 *   carrier under goal on >= 5 loads   -> filter the page by that carrier
 *   overdue customer invoices          -> open them
 *   lane with a negative margin        -> filter the page by its customer list
 * Layout: classic strip + attention column; then open loads by stage beside
 * unpaid, the three rankings, the schedule.
 * Deviations: bars are plain CSS + an SVG polyline for the previous period (no
 * chart library, so the console tokens drive light and dark mode); volume
 * deltas (loads, avg per load) stay grey.
 */
const METRICS = [
    { key: "revenue", label: _t("Revenue"), money: true, good: "up", icon: "payments",
      hint: _t("Customer price of the loads delivered in the period.") },
    { key: "margin", label: _t("Margin"), money: true, good: "up", icon: "savings",
      hint: _t("Customer price minus carrier cost of the loads delivered in the period.") },
    { key: "loads", label: _t("Loads delivered"), good: "flat", icon: "local_shipping",
      hint: _t("Loads marked delivered in the period.") },
    { key: "on_time", label: _t("On time"), pct: true, good: "up", icon: "schedule",
      hint: _t("Share of delivered loads that arrived by their ETA (loads without an ETA are left out).") },
    { key: "per_load", label: _t("Avg per load"), money: true, good: "flat", icon: "sell",
      hint: _t("Revenue divided by loads delivered.") },
];

const FILTERS = [
    { key: "modes", option: "modes", label: _t("Mode"), icon: "local_shipping" },
    { key: "customer_ids", option: "customers", label: _t("Customer"), icon: "business_center" },
    { key: "carrier_ids", option: "carriers", label: _t("Carrier"), icon: "handshake" },
    { key: "origins", option: "origins", label: _t("Origin"), icon: "my_location" },
    { key: "destinations", option: "destinations", label: _t("Destination"), icon: "location_on" },
    { key: "product_ids", option: "products", label: _t("Commodity"), icon: "inventory_2" },
    { key: "user_ids", option: "users", label: _t("Salesperson"), icon: "person" },
];
const emptyFilters = () => Object.fromEntries(FILTERS.map((f) => [f.key, []]));
const emptySearch = () => Object.fromEntries(FILTERS.map((f) => [f.key, ""]));

const WEEKDAYS = [_t("Mon"), _t("Tue"), _t("Wed"), _t("Thu"), _t("Fri"), _t("Sat"), _t("Sun")];

// what the calendar can show: one colour per kind, red only for late loads
const CAL_KINDS = [
    { key: "all", label: _t("All") },
    { key: "pickups", label: _t("Pickups"), row: "pickup" },
    { key: "delivered", label: _t("Delivered"), row: "delivered" },
    { key: "due", label: _t("Due"), row: "due" },
];
const KIND_LABELS = { pickup: _t("Pickup"), delivered: _t("Delivered"), due: _t("Due") };

const PERIODS = [
    { key: "month", label: _t("Month") },
    { key: "quarter", label: _t("Quarter") },
    { key: "year", label: _t("Year") },
];

export class FreightDashboard extends Component {
    static template = "freight_management_system.Dashboard";
    static components = { Dropdown, DropdownItem };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.periods = PERIODS;
        this.filterDefs = FILTERS;
        this.weekdayLabels = WEEKDAYS;
        this.calKinds = CAL_KINDS;
        this.kindLabels = KIND_LABELS;
        this.state = proxy({
            data: null,
            loading: true,
            period: "month",
            metric: "revenue",
            hover: null,
            hoverRc: null,
            updatedAt: "",
            filters: emptyFilters(),
            scope: "",
            filterSearch: emptySearch(),
            calMonth: DateTime.now().toFormat("yyyy-LL"),
            calendar: null,
            calKind: "all",
            calDay: DateTime.now().toISODate(),
            dayRows: null,
        });
        onWillStart(() => this.load());
    }

    get filterArgs() {
        return {
            ...Object.fromEntries(FILTERS.map((f) => [f.key, [...this.state.filters[f.key]]])),
            scope: this.state.scope,
        };
    }

    async load(period = this.state.period) {
        this.state.loading = true;
        const [data, calendar] = await Promise.all([
            this.orm.call("stock.picking", "freight_dashboard_data", [period, this.filterArgs]),
            this.orm.call("stock.picking", "freight_dashboard_calendar", [this.state.calMonth, this.filterArgs]),
        ]);
        this.state.period = period;
        this.state.data = data;
        this.state.calendar = calendar;
        this.loadDay();
        this.state.hover = null;
        this.state.hoverRc = null;
        this.state.loading = false;
        this.state.updatedAt = DateTime.now().toFormat("HH:mm");
    }

    async loadCalendar() {
        this.state.calendar = await this.orm.call("stock.picking", "freight_dashboard_calendar", [this.state.calMonth, this.filterArgs]);
        await this.loadDay();
    }

    /** The agenda of the selected day (shown beside the month). */
    async loadDay() {
        const day = this.state.calDay;
        const rows = await this.orm.call("stock.picking", "freight_dashboard_day", [day, this.filterArgs]);
        if (day === this.state.calDay) {
            this.state.dayRows = rows;
        }
    }

    // ------------------------------------------------------------------ filters
    /** My shipments, my team's, or the whole company's (only the scopes the server allows). */
    setScope(scope) {
        this.state.scope = scope;
        this.load();
    }

    get scopeButtons() {
        const labels = { mine: _t("My shipments"), team: _t("My team"), all: _t("Whole company") };
        return (this.state.data?.scopes || []).map((key) => ({ key, label: labels[key] }));
    }

    filterOptions(def) {
        const options = this.state.data?.options?.[def.option] || [];
        const term = (this.state.filterSearch[def.key] || "").trim().toLowerCase();
        return term ? options.filter((o) => o.name.toLowerCase().includes(term)) : options;
    }

    isFiltered(key, id) {
        return this.state.filters[key].includes(id);
    }

    toggleFilter(key, id) {
        const list = this.state.filters[key];
        this.state.filters[key] = list.includes(id) ? list.filter((v) => v !== id) : [...list, id];
        this.load();
    }

    clearFilter(key) {
        this.state.filters[key] = [];
        this.state.filterSearch[key] = "";
        this.load();
    }

    clearFilters() {
        for (const def of FILTERS) {
            this.state.filters[def.key] = [];
            this.state.filterSearch[def.key] = "";
        }
        this.load();
    }

    /** Selected values as removable chips, in the order of the filter bar. */
    get activeFilters() {
        const chips = [];
        for (const def of FILTERS) {
            const options = this.state.data?.options?.[def.option] || [];
            for (const id of this.state.filters[def.key]) {
                const option = options.find((o) => o.id === id);
                chips.push({ key: def.key, id, group: def.label, name: option ? option.name : String(id) });
            }
        }
        return chips;
    }

    filterButtonLabel(def) {
        const selected = this.state.filters[def.key];
        if (selected.length === 1) {
            const option = (this.state.data?.options?.[def.option] || []).find((o) => o.id === selected[0]);
            return option ? option.name : def.label;
        }
        return def.label;
    }

    // ------------------------------------------------------------------ format
    /** Whole currency units on the dashboard; "exact" keeps cents (invoices). */
    money(value, { compact = false, exact = false } = {}) {
        if (value === null || value === undefined) {
            return "—";
        }
        const id = this.state.data.currency_id;
        if (compact) {
            return formatCurrency(value, id, { humanReadable: true, digits: [0, 0] });
        }
        return formatCurrency(value, id, exact ? {} : { digits: [0, 0] });
    }

    format(metric, value, opts = {}) {
        if (value === null || value === undefined) {
            return "—";
        }
        if (metric.money) {
            return this.money(value, opts);
        }
        return metric.pct ? `${value}%` : String(value);
    }

    get periodLabel() {
        const start = DateTime.fromISO(this.state.data.start);
        if (this.state.period === "year") {
            return start.toFormat("yyyy");
        }
        if (this.state.period === "quarter") {
            return `Q${start.quarter} ${start.toFormat("yyyy")}`;
        }
        return start.toFormat("LLLL yyyy");
    }

    get prevLabel() {
        const start = DateTime.fromISO(this.state.data.prev_start);
        if (this.state.period === "year") {
            return start.toFormat("yyyy");
        }
        return this.state.period === "quarter" ? `Q${start.quarter}` : start.toFormat("LLL");
    }

    get prevRange() {
        const a = DateTime.fromISO(this.state.data.prev_start);
        const b = DateTime.fromISO(this.state.data.prev_upto);
        return _t("Compared with %(from)s – %(to)s, the same number of days into the previous period.", {
            from: a.toFormat("d LLL"),
            to: b.toFormat("d LLL yyyy"),
        });
    }

    // ------------------------------------------------------------------ KPIs
    get tiles() {
        const { totals, prev, goal } = this.state.data;
        return METRICS.map((metric) => {
            const value = totals[metric.key];
            const tile = { ...metric, value, display: this.format(metric, value), delta: this.delta(metric, value, prev[metric.key], prev.loads) };
            if (metric.key === "margin" && totals.margin_pct !== null) {
                tile.fact = `${totals.margin_pct}%`;
            }
            if (metric.key === "on_time") {
                tile.problem = totals.timed >= 5 && value !== null && value < goal;
                tile.goal = goal;
                tile.fill = value === null ? 0 : value;
            }
            return tile;
        });
    }

    /** Comparison with the same elapsed span of the previous period. */
    delta(metric, value, prev, prevLoads) {
        if (value === null || value === undefined) {
            return null;
        }
        if (prev === null || prev === undefined || prevLoads < 5) {
            // tiny base: plain "was …", never a loud percentage
            return { text: _t("was %s", this.format(metric, prev ?? null)), tone: "flat" };
        }
        if (metric.pct) {
            const pts = value - prev;
            return {
                text: pts ? `${pts > 0 ? "▲" : "▼"} ${Math.abs(pts)} pts` : "±0 pts",
                tone: !pts ? "flat" : pts > 0 ? "up" : "down",
            };
        }
        if (!prev) {
            return { text: _t("was %s", this.format(metric, prev)), tone: "flat" };
        }
        const pct = Math.round(((value - prev) / Math.abs(prev)) * 100);
        if (!pct) {
            return { text: "±0%", tone: "flat" };
        }
        const tone = metric.good === "flat" ? "flat" : pct > 0 ? "up" : "down";
        return { text: `${pct > 0 ? "▲" : "▼"} ${Math.abs(pct)}%`, tone, baseline: true };
    }

    selectMetric(key) {
        this.state.metric = key;
        this.state.hover = null;
    }

    setPeriod(key) {
        if (key !== this.state.period) {
            this.load(key);
        }
    }

    // ------------------------------------------------------------------ chart
    get metric() {
        return METRICS.find((m) => m.key === this.state.metric);
    }

    get chart() {
        const { series, prev_series, goal } = this.state.data;
        const key = this.state.metric;
        const values = series.map((b) => (b.future ? null : b[key]));
        const prevValues = series.map((_b, i) => (prev_series[i] ? prev_series[i][key] : null));
        let max = Math.max(0, ...values.filter((v) => v !== null), ...prevValues.filter((v) => v !== null));
        if (this.metric.pct) {
            max = 100;
        }
        const top = niceCeil(max || 1);
        const bars = series.map((bucket, i) => ({
            index: i,
            bucket,
            value: values[i],
            prev: prevValues[i],
            height: values[i] ? (values[i] / top) * 100 : 0,
            low: Boolean(this.metric.pct && values[i] !== null && values[i] < goal),
            label: this.tickLabel(bucket, i),
        }));
        const n = series.length;
        const points = prevValues
            .map((v, i) => (v === null ? null : `${((i + 0.5) / n) * 100},${100 - (v / top) * 100}`))
            .filter(Boolean)
            .join(" ");
        const empty = !values.some((v) => v);
        return {
            bars,
            points,
            empty,
            // an empty chart has no scale to show: label only the zero line
            grid: [top, top / 2, 0].map((v) => ({ v, label: empty && v ? "" : this.format(this.metric, v, { compact: true }) })),
            goal: this.metric.pct ? 100 - goal : null,
        };
    }

    tickLabel(bucket, i) {
        const d = DateTime.fromISO(bucket.start);
        if (this.state.period === "year") {
            return d.toFormat("LLL");
        }
        if (this.state.period === "quarter") {
            return i % 2 === 0 ? d.toFormat("d LLL") : "";
        }
        return i === 0 || (i + 1) % 5 === 0 ? d.toFormat("d") : "";
    }

    bucketTitle(bucket) {
        const d = DateTime.fromISO(bucket.start);
        if (this.state.period === "year") {
            return d.toFormat("LLLL yyyy");
        }
        if (this.state.period === "quarter") {
            return _t("Week of %s", d.toFormat("d LLL"));
        }
        return d.toFormat("ccc d LLL");
    }

    get tip() {
        const i = this.state.hover;
        if (i === null || !this.state.data) {
            return null;
        }
        const bar = this.chart.bars[i];
        if (!bar || bar.bucket.future) {
            return null;
        }
        return {
            left: Math.min(Math.max(((i + 0.5) / this.chart.bars.length) * 100, 8), 92),
            bottom: Math.min(bar.height, 52),
            title: this.bucketTitle(bar.bucket) + (bar.bucket.partial ? ` · ${_t("so far")}` : ""),
            value: this.format(this.metric, bar.value),
            prev: bar.prev === null ? null : this.format(this.metric, bar.prev),
            loads: bar.bucket.loads,
        };
    }

    // ------------------------------------------------------------------ pipeline
    get pipeline() {
        const { rows, total, late } = this.state.data.pipeline;
        const max = Math.max(1, ...rows.map((r) => r.loads));
        const value = rows.reduce((sum, r) => sum + r.value, 0);
        return { total, late, value, rows: rows.map((r) => ({ ...r, width: (r.loads / max) * 100 })) };
    }

    // ------------------------------------------------------------------ calendar
    get calendar() {
        const cal = this.state.calendar;
        const first = DateTime.fromISO(`${this.state.calMonth}-01`);
        const days = cal ? cal.days : {};
        const kind = this.state.calKind;
        const count = (d) => (kind === "all" ? d.pickups + d.delivered + d.due : d[kind]);
        const values = Object.values(days).map(count);
        const max = Math.max(1, ...values);
        const today = cal ? cal.today : DateTime.now().toISODate();
        const cells = [];
        for (let i = 1; i < first.weekday; i++) {
            cells.push({ key: `pad${i}`, pad: true });
        }
        for (let d = 1; d <= first.daysInMonth; d++) {
            const date = first.set({ day: d });
            const iso = date.toISODate();
            const info = days[iso] || { pickups: 0, delivered: 0, due: 0, late: 0, revenue: 0 };
            const total = count(info);
            cells.push({
                key: iso,
                iso,
                day: d,
                ...info,
                total,
                show: {
                    pickups: ["all", "pickups"].includes(kind) && info.pickups,
                    delivered: ["all", "delivered"].includes(kind) && info.delivered,
                    due: ["all", "due"].includes(kind) && info.due,
                },
                // 0..4: how busy the day is, as a slim bar along the cell's bottom edge
                load: total ? Math.round((total / max) * 100) : 0,
                selected: iso === this.state.calDay,
                today: iso === today,
                past: iso < today,
                weekend: date.weekday > 5,
            });
        }
        const sum = (k) => Object.values(days).reduce((s, d) => s + d[k], 0);
        return {
            label: first.toFormat("LLLL yyyy"),
            cells,
            totals: { pickups: sum("pickups"), delivered: sum("delivered"), due: sum("due"), late: sum("late") },
            isCurrent: this.state.calMonth === DateTime.now().toFormat("yyyy-LL"),
        };
    }

    dayTitle(cell) {
        const parts = [DateTime.fromISO(cell.iso).toFormat("cccc d LLLL")];
        if (cell.pickups) {
            parts.push(_t("%s pickup(s)", cell.pickups));
        }
        if (cell.delivered) {
            parts.push(_t("%(n)s delivered · %(rev)s", { n: cell.delivered, rev: this.money(cell.revenue) }));
        }
        if (cell.due - cell.late) {
            parts.push(_t("%s due", cell.due - cell.late));
        }
        if (cell.late) {
            parts.push(_t("%s late (past ETA)", cell.late));
        }
        return parts.join("\n");
    }

    shiftMonth(step) {
        const month = step === 0
            ? DateTime.now()
            : DateTime.fromISO(`${this.state.calMonth}-01`).plus({ months: step });
        this.state.calMonth = month.toFormat("yyyy-LL");
        // keep a day of the shown month selected: today in this month, else the 1st
        const now = DateTime.now();
        this.state.calDay = month.hasSame(now, "month") ? now.toISODate() : month.startOf("month").toISODate();
        this.state.dayRows = null;
        this.loadCalendar();
    }

    selectDay(cell) {
        this.state.calDay = cell.iso;
        this.state.dayRows = null;
        this.loadDay();
    }

    setCalKind(key) {
        this.state.calKind = key;
    }

    calKindCount(key) {
        const t = this.calendar.totals;
        return key === "all" ? t.pickups + t.delivered + t.due : t[key];
    }

    get dayLabel() {
        const day = DateTime.fromISO(this.state.calDay);
        const today = DateTime.now().startOf("day");
        const diff = Math.round(day.diff(today, "days").days);
        const rel = { 0: _t("Today"), 1: _t("Tomorrow"), "-1": _t("Yesterday") }[diff];
        return { title: day.toFormat("cccc d LLLL"), rel };
    }

    /** Agenda rows, narrowed to the kind picked above the month. */
    get dayAgenda() {
        const rows = this.state.dayRows || [];
        const kind = CAL_KINDS.find((k) => k.key === this.state.calKind);
        return kind.row ? rows.filter((r) => r.kind === kind.row) : rows;
    }

    kindClass(row) {
        if (row.late) {
            return "o_k_late";
        }
        return { pickup: "o_k_pickups", delivered: "o_k_delivered", due: "o_k_due" }[row.kind];
    }

    async openShipment(row) {
        const action = await this.orm.call("stock.picking", "action_freight_open", [[row.id]]);
        this.action.doAction(action, { onClose: () => this.load() });
    }

    openDay() {
        this.open("day", this.state.calDay);
    }

    // ------------------------------------------------------------------ chart figures
    get bucketUnit() {
        return { year: _t("month"), quarter: _t("week") }[this.state.period] || _t("day");
    }

    /** Three facts under the main chart: average and best bucket, transit time. */
    get chartFacts() {
        const live = this.state.data.series.filter((b) => !b.future);
        const vals = live.map((b) => b[this.state.metric]).filter((v) => v !== null && v !== undefined);
        const facts = [];
        if (vals.length) {
            const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
            const bestValue = Math.max(...vals);
            const best = live.find((b) => b[this.state.metric] === bestValue);
            const fmt = (v) => (this.metric.pct ? `${Math.round(v)}%` : this.metric.money ? this.money(v, { compact: true }) : String(Math.round(v * 10) / 10));
            facts.push({ label: _t("Avg per %s", this.bucketUnit), value: fmt(avg) });
            if (bestValue) {
                facts.push({ label: _t("Best %s", this.bucketUnit), value: `${fmt(bestValue)} · ${this.tickLabelLong(best)}` });
            }
        }
        const transit = this.state.data.transit_days;
        facts.push({ label: _t("Avg transit"), value: transit === null ? "—" : _t("%s d", transit) });
        return facts;
    }

    tickLabelLong(bucket) {
        const d = DateTime.fromISO(bucket.start);
        return this.state.period === "year" ? d.toFormat("LLL") : d.toFormat("d LLL");
    }

    // ------------------------------------------------------------------ needs attention
    /** Problems as noun + number + action; red only for late and overdue. */
    get attention() {
        const d = this.state.data;
        const items = [];
        const late = d.pipeline.late;
        if (late) {
            items.push({ key: "late", icon: "schedule", tone: "down", label: _t("Late loads"), detail: _t("past their ETA"),
                         value: String(late), action: _t("View"), run: () => this.open("late") });
        }
        const recv = d.receivables;
        if (recv.overdue_count) {
            items.push({ key: "overdue", icon: "receipt_long", tone: "down", label: _t("Overdue invoices"),
                         detail: _t("%s unpaid past due date", recv.overdue_count),
                         value: this.money(recv.overdue, { compact: true }), action: _t("View"),
                         run: () => this.open("invoices", recv.overdue_ids) });
        }
        for (const c of d.carriers.filter((c) => c.low)) {
            items.push({ key: `carrier${c.id}`, icon: "local_shipping", tone: "warn", label: c.name,
                         detail: _t("on time, goal %s%", d.goal), value: `${c.on_time}%`, action: _t("Filter"),
                         run: () => this.toggleFilter("carrier_ids", c.id) });
        }
        for (const lane of d.losing_lanes) {
            items.push({ key: `lane${lane.origin}${lane.destination}`, icon: "trending_down", tone: "warn",
                         label: `${lane.origin} → ${lane.destination}`, detail: _t("margin this period"),
                         value: this.money(lane.margin, { compact: true }), action: null });
        }
        return items;
    }

    /** Carrier on-time bar: fill to the rate, tick at the goal. */
    onTimeBar(c) {
        return `--v:${c.on_time ?? 0}%;--g:${this.state.data.goal}%`;
    }

    // ------------------------------------------------------------------ lists
    maxOf(list, key) {
        return Math.max(1, ...list.map((r) => r[key] || 0));
    }

    share(row, list, key) {
        return `width:${((row[key] || 0) / this.maxOf(list, key)) * 100}%`;
    }

    dueLabel(row) {
        if (!row.due) {
            return "—";
        }
        if (row.days > 0) {
            return _t("%sd overdue", row.days);
        }
        if (row.days === 0) {
            return _t("due today");
        }
        return _t("due %s", DateTime.fromISO(row.due).toFormat("d LLL"));
    }

    // ------------------------------------------------------------------ actions
    async open(kind, key) {
        const action = await this.orm.call("stock.picking", "freight_dashboard_open", [kind, key ?? null, this.filterArgs]);
        if (action) {
            this.action.doAction(action, { onClose: () => this.load() });
        }
    }
}

function niceCeil(value) {
    const exp = Math.pow(10, Math.floor(Math.log10(value)));
    const f = value / exp;
    const nice = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
    return nice * exp;
}

registry.category("actions").add("freight_management_system.dashboard", FreightDashboard);
