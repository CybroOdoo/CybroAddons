/** @odoo-module **/

import { Component, onWillStart, onWillUnmount, proxy, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadJS } from "@web/core/assets";
import { user } from "@web/core/user";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { useLayoutEffect } from "@web/owl2/utils";

const DATE_MIN = "1900-01-01";
const DATE_MAX = "2999-12-31";
// The dashboard looks for fresh data every minute while temperature points are
// monitored, and every five minutes otherwise.
const TICK_MS = 60000;
const SLOW_REFRESH_TICKS = 5;
// Rows of the "Needs attention" queue shown before "Show all".
const ATTENTION_COLLAPSED = 5;
// The card grid has twelve columns; a widget size is a preferred width.
const GRID_COLUMNS = 12;
const SIZE_SPANS = { quarter: 3, third: 4, half: 6, wide: 8, full: 12 };
// Chart types drawn as a circle: one colour per value, no axes.
const ROUND_CHARTS = ["doughnut", "pie", "polarArea"];
// Monitoring points shown as pills before the selector becomes a dropdown.
const POINT_PILLS_MAX = 4;

/**
 * Pharma overview dashboard.
 *
 * All figures come from one server call (`pharma.dashboard.get_data`); every
 * pharma module adds its own tiles, queue rows and widgets on the server, so
 * this component only knows how to draw the generic widget types, laid out as
 * one page with a section per domain (quality, production, cold chain, ...):
 * `stats`, `pipeline`, `list`, `chart` and `temperature`.
 *
 * A `chart` widget has a `chart_type`: `bar` (optionally `horizontal` or
 * `stacked`), `line` (smooth, filled area), `doughnut`, `pie` or `polarArea`.
 * A dataset is coloured either as a whole (`color`) or per value (`colors`).
 */
export class PharmaDashboard extends Component {
    static template = "pharmaceutical_base.PharmaDashboard";

    rootRef = signal.ref();

    setup() {
        this.actionService = useService("action");
        this.orm = useService("orm");

        this.dateMin = DATE_MIN;
        this.dateMax = DATE_MAX;
        this.presets = [
            { key: "7", label: _t("7 days"), days: 7 },
            { key: "30", label: _t("30 days"), days: 30 },
            { key: "90", label: _t("90 days"), days: 90 },
            { key: "365", label: _t("12 months"), days: 365 },
        ];
        this.charts = [];
        this.ticks = 0;

        const today = luxon.DateTime.local();
        let greeting = _t("Good morning");
        if (today.hour >= 12 && today.hour < 17) {
            greeting = _t("Good afternoon");
        } else if (today.hour >= 17) {
            greeting = _t("Good evening");
        }

        this.state = proxy({
            userName: user.name || _t("User"),
            greeting,
            preset: "30",
            startDate: today.minus({ days: 29 }).toFormat("yyyy-MM-dd"),
            endDate: today.toFormat("yyyy-MM-dd"),
            loading: true,
            // True when the last server call failed: the figures on screen
            // are then stale (or absent) and the user is told so.
            failed: false,
            data: null,
            attentionExpanded: false,
            tempPointId: null,
            tempSeries: null,
            renderTick: 0,
        });

        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this.load();
        });

        this.timer = browser.setInterval(() => this.onTick(), TICK_MS);
        onWillUnmount(() => {
            browser.clearInterval(this.timer);
            this.destroyCharts();
        });

        useLayoutEffect(
            () => this.renderCharts(),
            () => [this.state.renderTick]
        );
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------

    async load() {
        this.state.loading = true;
        try {
            const data = await this.orm.call("pharma.dashboard", "get_data", [
                { date_from: this.state.startDate, date_to: this.state.endDate },
            ]);
            this.state.data = data;
            this.state.failed = false;
            const points = this.temperaturePoints;
            if (!points.some((point) => point.id === this.state.tempPointId)) {
                this.state.tempPointId = points.length ? points[0].id : null;
            }
            await this.loadTemperature();
        } catch {
            this.state.failed = true;
        } finally {
            this.state.loading = false;
            this.state.renderTick++;
        }
    }

    async loadTemperature() {
        if (!this.state.tempPointId) {
            this.state.tempSeries = null;
            return;
        }
        try {
            this.state.tempSeries = await this.orm.call(
                "pharma.dashboard",
                "get_temperature_series",
                [this.state.tempPointId]
            );
        } catch {
            this.state.tempSeries = null;
        }
    }

    onTick() {
        this.ticks++;
        if (document.hidden || this.state.loading) {
            return;
        }
        if (this.temperaturePoints.length || this.ticks % SLOW_REFRESH_TICKS === 0) {
            this.load();
        }
    }

    // ------------------------------------------------------------------
    // Getters used by the template
    // ------------------------------------------------------------------

    get generatedAt() {
        const data = this.state.data;
        if (!data) {
            return "";
        }
        const dt = luxon.DateTime.fromSQL(data.generated_at, { zone: "utc" }).toLocal();
        return dt.isValid ? dt.toFormat("HH:mm") : "";
    }

    get attentionRows() {
        const rows = this.state.data ? this.state.data.attention : [];
        return this.state.attentionExpanded ? rows : rows.slice(0, ATTENTION_COLLAPSED);
    }

    get attentionHidden() {
        const rows = this.state.data ? this.state.data.attention : [];
        return Math.max(rows.length - ATTENTION_COLLAPSED, 0);
    }

    /** Every widget the server sent, in display order. */
    get everyWidget() {
        const data = this.state.data;
        return data ? data.tabs.flatMap((section) => section.widgets) : [];
    }

    /**
     * Cards flagged "top" sit beside the exception queue while it is
     * collapsed. Expanding the queue gives it the full row, and the cards
     * return to their usual place in the grid.
     */
    get topWidgets() {
        if (this.state.attentionExpanded) {
            return [];
        }
        return this.everyWidget.filter((widget) => widget.top);
    }

    /** Widgets of the grid: all of them, minus those currently promoted. */
    get allWidgets() {
        const promoted = this.topWidgets;
        return this.everyWidget.filter((widget) => !promoted.includes(widget));
    }

    /**
     * Pack the grid cards into rows of twelve columns, in display order.
     * Each card starts from its preferred width (a chart with nothing to
     * show only asks for a quarter); a row that the next card does not fit
     * in is stretched so its cards share the whole width. A card that is
     * absent, hidden or promoted to the top therefore never leaves a hole.
     *
     * @returns {Map<string, number>} columns taken by each widget key
     */
    get gridSpans() {
        const spans = new Map();
        let row = [];
        let used = 0;
        const closeRow = () => {
            if (!row.length) {
                return;
            }
            let left = GRID_COLUMNS;
            row.forEach(([key, span], index) => {
                const last = index === row.length - 1;
                const share = last ? left : Math.round((span * GRID_COLUMNS) / used);
                spans.set(key, share);
                left -= share;
            });
            row = [];
            used = 0;
        };
        for (const widget of this.allWidgets) {
            let span = SIZE_SPANS[widget.size] || SIZE_SPANS.half;
            if (widget.type === "chart" && !this.chartHasData(widget)) {
                span = Math.min(span, SIZE_SPANS.quarter);
            }
            if (used + span > GRID_COLUMNS) {
                closeRow();
            }
            row.push([widget.key, span]);
            used += span;
        }
        closeRow();
        return spans;
    }

    widgetSpan(widget) {
        return this.gridSpans.get(widget.key) || GRID_COLUMNS;
    }

    /** Stacked figures only suit a narrow card. */
    isStacked(widget) {
        return Boolean(widget.stack) && this.widgetSpan(widget) <= SIZE_SPANS.third;
    }

    get temperaturePoints() {
        const data = this.state.data;
        if (!data) {
            return [];
        }
        for (const tab of data.tabs) {
            const widget = tab.widgets.find((w) => w.type === "temperature");
            if (widget) {
                return widget.points;
            }
        }
        return [];
    }

    tagClass(level) {
        return level === "danger" ? "tag-danger" : level === "warn" ? "tag-gold" : "tag-teal";
    }

    levelIcon(level) {
        return level === "danger" ? "warning" : level === "warn" ? "schedule" : "check_circle";
    }

    isRoundChart(widget) {
        return ROUND_CHARTS.includes(widget.chart_type);
    }

    pointsAsPills(widget) {
        return widget.points.length <= POINT_PILLS_MAX;
    }

    scopeLabel(widget) {
        return widget.scope === "period" ? _t("Selected period") : _t("Now");
    }

    pointStateLabel(state) {
        return (
            {
                ok: _t("In range"),
                warning: _t("Warning"),
                excursion: _t("Excursion"),
                offline: _t("Offline"),
            }[state] || ""
        );
    }

    chartHasData(widget) {
        if (widget.type === "temperature") {
            return Boolean(this.state.tempSeries && this.state.tempSeries.has_data);
        }
        return (
            widget.labels.length > 0 &&
            widget.datasets.some((dataset) => dataset.data.some((value) => value))
        );
    }

    // ------------------------------------------------------------------
    // Handlers
    // ------------------------------------------------------------------

    openAction(action) {
        if (action) {
            this.actionService.doAction(action);
        }
    }

    toggleAttention() {
        this.state.attentionExpanded = !this.state.attentionExpanded;
    }

    async selectPoint(pointId) {
        this.state.tempPointId = Number(pointId);
        await this.loadTemperature();
        this.state.renderTick++;
    }

    onPointSelect(ev) {
        this.selectPoint(ev.target.value);
    }

    setPreset(preset) {
        const today = luxon.DateTime.local();
        this.state.preset = preset.key;
        this.state.startDate = today.minus({ days: preset.days - 1 }).toFormat("yyyy-MM-dd");
        this.state.endDate = today.toFormat("yyyy-MM-dd");
        this.load();
    }

    onStartDateChange(ev) {
        this.state.startDate = this.clampDate(ev.target.value, this.state.startDate);
        this.onDateChange();
    }

    onEndDateChange(ev) {
        this.state.endDate = this.clampDate(ev.target.value, this.state.endDate);
        this.onDateChange();
    }

    onDateChange() {
        if (this.state.endDate < this.state.startDate) {
            this.state.endDate = this.state.startDate;
        }
        this.state.preset = "";
        this.load();
    }

    clampDate(value, fallback) {
        const dt = luxon.DateTime.fromISO(value || "");
        if (!dt.isValid) {
            return fallback;
        }
        const text = dt.toFormat("yyyy-MM-dd");
        if (text < DATE_MIN) {
            return DATE_MIN;
        }
        return text > DATE_MAX ? DATE_MAX : text;
    }

    // ------------------------------------------------------------------
    // Charts
    // ------------------------------------------------------------------

    destroyCharts() {
        for (const chart of this.charts) {
            chart.destroy();
        }
        this.charts = [];
    }

    renderCharts() {
        this.destroyCharts();
        const root = this.rootRef();
        if (!root || !window.Chart) {
            return;
        }
        const widgets = this.allWidgets;
        for (const canvas of root.querySelectorAll("canvas[data-widget]")) {
            const widget = widgets.find((w) => w.key === canvas.dataset.widget);
            if (!widget || !this.chartHasData(widget)) {
                continue;
            }
            const palette = this.getPalette(canvas);
            const config =
                widget.type === "temperature"
                    ? this.temperatureChartConfig(canvas, palette)
                    : this.widgetChartConfig(canvas, widget, palette);
            this.charts.push(new Chart(canvas.getContext("2d"), config));
        }
    }

    getPalette(el) {
        const css = getComputedStyle(el);
        const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
        return {
            primary: v("--pd-chart-released", "#0b4650"),
            aqua: v("--pd-aqua", "#2a7f86"),
            gold: v("--pd-gold", "#e6a23c"),
            gold_light: v("--pd-gold-light", "#f5c66b"),
            strong: v("--pd-strong", "#072b33"),
            surface: v("--pd-surface", "#ffffff"),
            danger: v("--pd-danger", "#b42318"),
            ink: v("--pd-ink", "#13292d"),
            muted: v("--pd-muted", "#56696c"),
            gridline: v("--pd-gridline", "#e3eceb"),
        };
    }

    hexToRgba(color, alpha) {
        const c = (color || "").trim();
        if (c.startsWith("#")) {
            let hex = c.slice(1);
            if (hex.length === 3) {
                hex = hex
                    .split("")
                    .map((ch) => ch + ch)
                    .join("");
            }
            if (hex.length === 6) {
                const r = parseInt(hex.slice(0, 2), 16);
                const g = parseInt(hex.slice(2, 4), 16);
                const b = parseInt(hex.slice(4, 6), 16);
                return `rgba(${r}, ${g}, ${b}, ${alpha})`;
            }
        }
        const rgbMatch = c.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)/);
        if (rgbMatch) {
            return `rgba(${rgbMatch[1]}, ${rgbMatch[2]}, ${rgbMatch[3]}, ${alpha})`;
        }
        return c;
    }

    verticalGradient(ctx, color, topAlpha, bottomAlpha) {
        const gradient = ctx.createLinearGradient(0, 0, 0, 220);
        gradient.addColorStop(0, this.hexToRgba(color, topAlpha));
        gradient.addColorStop(1, this.hexToRgba(color, bottomAlpha));
        return gradient;
    }

    legendOptions(palette, display) {
        return {
            display,
            position: "bottom",
            align: "start",
            labels: {
                boxWidth: 10,
                boxHeight: 10,
                usePointStyle: true,
                pointStyle: "rectRounded",
                padding: 14,
                color: palette.ink,
                font: { size: 11.5, weight: "600" },
            },
        };
    }

    tooltipOptions() {
        return {
            backgroundColor: "#072b33",
            titleColor: "#ffffff",
            bodyColor: "#ffffff",
            padding: 10,
            cornerRadius: 10,
        };
    }

    chartClickHandlers(widget) {
        const clickable = Boolean(widget.action || (widget.actions && widget.actions.length));
        return {
            onHover: (event, elements) => {
                if (event.native && event.native.target) {
                    event.native.target.style.cursor =
                        clickable && elements.length ? "pointer" : "default";
                }
            },
            onClick: (_event, elements) => {
                if (!elements.length) {
                    return;
                }
                const perLabel = widget.actions && widget.actions[elements[0].index];
                this.openAction(perLabel || widget.action);
            },
        };
    }

    widgetChartConfig(canvas, widget, palette) {
        if (this.isRoundChart(widget)) {
            return this.roundChartConfig(widget, palette);
        }
        const ctx = canvas.getContext("2d");
        const isLine = widget.chart_type === "line";
        const horizontal = Boolean(widget.horizontal);
        const stacked = Boolean(widget.stacked);
        const datasets = widget.datasets.map((dataset) => {
            const color = palette[dataset.color] || palette.primary;
            if (isLine) {
                return {
                    label: dataset.label,
                    data: dataset.data,
                    borderColor: color,
                    backgroundColor: this.verticalGradient(ctx, color, 0.28, 0.02),
                    borderWidth: 2.5,
                    tension: 0.4,
                    fill: true,
                    pointBackgroundColor: color,
                    pointBorderColor: palette.surface,
                    pointBorderWidth: 1.5,
                    pointRadius: dataset.data.length > 40 ? 0 : 3.5,
                    pointHoverRadius: 6,
                };
            }
            return {
                label: dataset.label,
                data: dataset.data,
                // `colors` gives every bar its own colour (e.g. expiry bands).
                backgroundColor: dataset.colors
                    ? dataset.colors.map((name) => palette[name] || palette.primary)
                    : color,
                borderRadius: 6,
                maxBarThickness: 26,
            };
        });
        const valueAxis = {
            stacked,
            beginAtZero: true,
            grid: { color: palette.gridline },
            border: { display: false },
            ticks: { color: palette.muted, precision: 0, font: { size: 11 } },
        };
        const labelAxis = {
            stacked,
            grid: { display: false },
            border: { display: false },
            ticks: {
                color: horizontal ? palette.ink : palette.muted,
                maxRotation: 0,
                autoSkip: !horizontal,
                maxTicksLimit: 12,
                font: { size: horizontal ? 12 : 11, weight: horizontal ? "600" : "400" },
            },
        };
        return {
            type: isLine ? "line" : "bar",
            data: { labels: widget.labels, datasets },
            options: {
                indexAxis: horizontal ? "y" : "x",
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 350 },
                interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
                ...this.chartClickHandlers(widget),
                plugins: {
                    legend: this.legendOptions(palette, datasets.length > 1),
                    tooltip: this.tooltipOptions(),
                },
                scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
            },
        };
    }

    /**
     * Doughnut, pie and polar-area charts: one coloured slice per label. The
     * legend names every slice with its value, so the chart reads without
     * relying on colour, and a doughnut shows the total in its centre.
     */
    roundChartConfig(widget, palette) {
        const dataset = widget.datasets[0];
        const fallback = ["primary", "gold", "aqua", "danger", "muted", "gold_light"];
        const colors = dataset.data.map((_value, index) => {
            const name = (dataset.colors && dataset.colors[index]) || fallback[index % fallback.length];
            return palette[name] || palette.primary;
        });
        const total = dataset.data.reduce((sum, value) => sum + (value || 0), 0);
        const isPolar = widget.chart_type === "polarArea";
        const isDoughnut = widget.chart_type === "doughnut";
        const legend = this.legendOptions(palette, true);
        const narrow = this.widgetSpan(widget) <= SIZE_SPANS.third;
        legend.position = narrow ? "bottom" : "right";
        legend.align = "center";
        legend.labels.pointStyle = "circle";
        legend.labels.generateLabels = (chart) =>
            chart.data.labels.map((label, index) => ({
                text: `${label}: ${dataset.data[index] || 0}`,
                fillStyle: colors[index],
                strokeStyle: colors[index],
                fontColor: palette.ink,
                lineWidth: 0,
                pointStyle: "circle",
                hidden: !chart.getDataVisibility(index),
                index,
            }));
        const tooltip = this.tooltipOptions();
        tooltip.callbacks = {
            label: (item) => {
                const value = item.raw || 0;
                const share = total ? Math.round((value * 100) / total) : 0;
                return ` ${item.label}: ${value} (${share}%)`;
            },
        };
        const centerTotal = {
            id: "pdCenterTotal",
            afterDraw: (chart) => {
                const meta = chart.getDatasetMeta(0);
                if (!meta.data.length) {
                    return;
                }
                const { x, y } = meta.data[0];
                const ctx = chart.ctx;
                ctx.save();
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.fillStyle = palette.strong;
                ctx.font = "700 24px 'Plus Jakarta Sans', 'Inter', sans-serif";
                ctx.fillText(String(total), x, y - 6);
                ctx.fillStyle = palette.muted;
                ctx.font = "600 11px 'Plus Jakarta Sans', 'Inter', sans-serif";
                ctx.fillText(_t("Total"), x, y + 14);
                ctx.restore();
            },
        };
        const options = {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 350 },
            ...this.chartClickHandlers(widget),
            plugins: { legend, tooltip },
        };
        if (isDoughnut) {
            options.cutout = "64%";
        }
        if (isPolar) {
            options.scales = {
                r: {
                    beginAtZero: true,
                    grid: { color: palette.gridline },
                    angleLines: { color: palette.gridline },
                    ticks: {
                        color: palette.muted,
                        precision: 0,
                        backdropColor: "transparent",
                        font: { size: 10 },
                    },
                },
            };
        }
        return {
            type: widget.chart_type,
            data: {
                labels: widget.labels,
                datasets: [
                    {
                        label: dataset.label,
                        data: dataset.data,
                        backgroundColor: isPolar
                            ? colors.map((color) => this.hexToRgba(color, 0.75))
                            : colors,
                        borderColor: palette.surface,
                        borderWidth: 2,
                        hoverOffset: isPolar ? 0 : 6,
                    },
                ],
            },
            options,
            plugins: isDoughnut ? [centerTotal] : [],
        };
    }

    temperatureChartConfig(canvas, palette) {
        const series = this.state.tempSeries;
        const values = series.values;
        const labels = series.labels;
        const min = series.limit_min;
        const max = series.limit_max;
        const hasBand = max > min;
        const isOut = (value) => hasBand && (value > max || value < min);
        const pointColors = values.map((v) => (isOut(v) ? palette.danger : palette.primary));
        const flat = (value) => labels.map(() => value);
        const limitLine = (label, value, color, extra = {}) => ({
            label,
            data: flat(value),
            borderColor: color,
            borderDash: [5, 5],
            borderWidth: 1.5,
            pointRadius: 0,
            pointHoverRadius: 0,
            fill: false,
            ...extra,
        });

        const datasets = [
            {
                label: _t("Temperature (°C)"),
                data: values,
                borderColor: palette.primary,
                borderWidth: 2.2,
                tension: 0.3,
                fill: false,
                pointBackgroundColor: pointColors,
                pointBorderColor: pointColors,
                pointRadius: values.map((v) => (isOut(v) ? 4 : values.length > 60 ? 0 : 2.5)),
                pointHoverRadius: 6,
                // Out-of-range stretches are drawn in the danger colour and
                // also carry larger points, so colour is not the only cue.
                segment: {
                    borderColor: (ctx) =>
                        isOut(ctx.p0.parsed.y) || isOut(ctx.p1.parsed.y)
                            ? palette.danger
                            : undefined,
                },
            },
        ];
        if (hasBand) {
            datasets.push(
                limitLine(_t("Upper limit (%s °C)", max), max, palette.danger),
                // Filled up to the upper limit: the allowed band.
                limitLine(_t("Lower limit (%s °C)", min), min, palette.aqua, {
                    fill: "-1",
                    backgroundColor: this.hexToRgba(palette.aqua, 0.1),
                })
            );
            for (const alert of [series.alert_max, series.alert_min]) {
                if (alert && alert !== max && alert !== min) {
                    datasets.push(
                        limitLine(_t("Alert level (%s °C)", alert), alert, palette.gold, {
                            borderDash: [2, 4],
                            borderWidth: 1.2,
                        })
                    );
                }
            }
        }
        return {
            type: "line",
            data: { labels, datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 350 },
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: this.legendOptions(palette, true),
                    tooltip: this.tooltipOptions(),
                },
                scales: {
                    y: {
                        grid: { color: palette.gridline },
                        border: { display: false },
                        ticks: {
                            color: palette.muted,
                            font: { size: 11 },
                            callback: (value) => `${value}°C`,
                        },
                    },
                    x: {
                        grid: { display: false },
                        border: { display: false },
                        ticks: {
                            color: palette.muted,
                            maxRotation: 0,
                            autoSkip: true,
                            maxTicksLimit: 8,
                            font: { size: 10.5 },
                        },
                    },
                },
            },
        };
    }
}

registry.category("actions").add("pharma_dashboard_action", PharmaDashboard);
