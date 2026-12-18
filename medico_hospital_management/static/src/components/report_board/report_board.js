/** @odoo-module **/

/**
 * Hospital reports as a drill-down screen rather than a print dialog.
 *
 * The four reports (Billing, OPD, IPD, Lab) are tabs of one screen, each
 * opened straight from its own menu entry - there is no wizard to fill in
 * first, the filters sit in the screen's own bar. A report starts at its
 * outermost grouping and opens a level at a time (models/hospital_report.py
 * holds the levels); the deepest level lists the records themselves, and a
 * record row opens its form. Expand all asks for that whole tree in one
 * call and rebuilds the hierarchy from it, so collapsing a branch
 * afterwards still works without going back to the server.
 *
 * The filter bar is not written here: the server describes the dropdowns
 * each report offers (get_report_config) and this draws whatever it is
 * given, so a filter is added in models/hospital_report.py alone.
 *
 * Print PDF and Export XLSX send the current type and filters back to
 * hospital.report, which rebuilds the whole tree - every level expanded -
 * so what is printed is what the screen shows after Expand all, not just
 * the branches that happen to be open.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { formatCurrency } from "@web/core/currency";
import {
    deserializeDate,
    deserializeDateTime,
    formatDate,
    formatDateTime,
} from "@web/core/l10n/dates";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { monthStartStr, todayStr } from "../hospital_dashboard/dashboard_common";

const MODEL = "hospital.report";

const TYPE_ICON = {
    billing: "payments",
    opd: "stethoscope",
    ipd: "bed",
    lab: "science",
};

export class HospitalReportBoard extends Component {
    static template = "medico_hospital_management.HospitalReportBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        // Each of the four Reports menu entries is its own ir.actions.client
        // record carrying a report_type, so the entry picked is the tab shown.
        const context = (this.props.action && this.props.action.context) || {};

        this.rowKey = 0;
        this.state = proxy({
            loading: true,
            busy: false,
            config: null,
            reportType: context.report_type || "billing",
            filters: this.emptyFilters(),
            columns: [],
            rows: [],
            totals: {},
            resModel: null,
            // Set when a branch (or the whole tree) hit the server's row cap.
            truncated: false,
        });

        this.debouncedReload = debounce(() => this.loadReport(), 300);

        onWillStart(async () => {
            this.state.config = await this.orm.call(MODEL, "get_report_config", []);
            const availableTypes = (this.state.config?.types || []).map((t) => t.value);
            if (availableTypes.length && !availableTypes.includes(this.state.reportType)) {
                this.state.reportType = availableTypes[0];
            }
            // Now that the specs are known, the bar has a key per dropdown.
            this.state.filters = this.emptyFilters();
            if (availableTypes.length) {
                await this.loadReport();
            } else {
                this.state.loading = false;
            }
        });
    }

    /** A fresh filter bar: this month, nothing else narrowed down. */
    emptyFilters() {
        const filters = { date_from: monthStartStr(), date_to: todayStr(), patient: "" };
        for (const specs of Object.values((this.state && this.state.config?.filters) || {})) {
            for (const spec of specs) {
                filters[spec.name] = false;
            }
        }
        return filters;
    }

    // ── Labels ──────────────────────────────────────────────────────────── //

    get types() {
        return (this.state.config && this.state.config.types) || [];
    }

    get typeLabel() {
        const type = this.types.find((t) => t.value === this.state.reportType);
        return type ? type.label : "";
    }

    typeIcon(value) {
        return TYPE_ICON[value] || "description";
    }

    /** The dropdowns this report offers, as the server described them. */
    get filterSpecs() {
        const filters = this.state.config && this.state.config.filters;
        return (filters && filters[this.state.reportType]) || [];
    }

    get rowCountLabel() {
        const n = this.state.totals.count || 0;
        return n === 1 ? _t("1 record") : _t("%s records", n);
    }

    // ── Cells ───────────────────────────────────────────────────────────── //

    /** Render one cell the way its column says - the PDF formats its own. */
    formatCell(column, value) {
        if (value === false || value === null || value === undefined || value === "") {
            return "";
        }
        if (column.type === "date") {
            return typeof value === "string" && value.length > 10
                ? formatDateTime(deserializeDateTime(value))
                : formatDate(deserializeDate(value));
        }
        if (column.type === "monetary") {
            return formatCurrency(value, this.state.config.currency_id);
        }
        return String(value);
    }

    cellClass(column) {
        return ["integer", "monetary"].includes(column.type) ? "hms-rb-num" : "";
    }

    rowIndent(row) {
        return `padding-left: ${8 + row.level * 18}px`;
    }

    // ── Loading ─────────────────────────────────────────────────────────── //

    /** The filters as the server takes them, without the ones this report ignores. */
    get filtersPayload() {
        const filters = {
            date_from: this.state.filters.date_from || false,
            date_to: this.state.filters.date_to || false,
            patient: this.state.filters.patient || "",
        };
        for (const spec of this.filterSpecs) {
            filters[spec.name] = this.state.filters[spec.name] || false;
        }
        return filters;
    }

    /** How many of this report's dropdowns are actually narrowing it down. */
    get activeFilterCount() {
        return this.filterSpecs.filter((spec) => this.state.filters[spec.name]).length
            + (this.state.filters.patient ? 1 : 0);
    }

    /** Wrap a server row into one the table can expand and collapse. */
    decorate(row, parentPath) {
        return {
            ...row,
            key: ++this.rowKey,
            path: row.is_group ? [...parentPath, row.value] : parentPath,
            expanded: false,
            loading: false,
            children: null,
        };
    }

    async loadReport() {
        if (
            this.state.filters.date_from &&
            this.state.filters.date_to &&
            this.state.filters.date_from > this.state.filters.date_to
        ) {
            this.state.filters.date_to = this.state.filters.date_from;
        }
        this.state.loading = true;
        try {
            const result = await this.orm.call(MODEL, "get_report", [
                this.state.reportType,
                this.filtersPayload,
            ]);
            this.state.columns = result.columns;
            this.state.totals = result.totals;
            this.state.resModel = result.res_model;
            this.state.truncated = false;
            this.state.rows = result.rows.map((row) => this.decorate(row, []));
        } catch (error) {
            this.state.rows = [];
            this.state.totals = { count: 0 };
            const message = (error.data && error.data.message) || error.message || _t("Failed to build the report.");
            this.notification.add(message, {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Filter bar ──────────────────────────────────────────────────────── //

    setReportType(value) {
        if (value === this.state.reportType) {
            return;
        }
        this.state.reportType = value;
        this.loadReport();
    }

    /** Dropdowns hand back strings; a record filter wants its id back. */
    setFilter(spec, value) {
        this.state.filters[spec.name] = value && spec.numeric ? parseInt(value, 10) : value || false;
        this.loadReport();
    }

    setDate(name, value) {
        this.state.filters[name] = value;
        if (this.state.filters.date_from && this.state.filters.date_to) {
            if (name === "date_from" && this.state.filters.date_from > this.state.filters.date_to) {
                // When "From" is pushed past "To", automatically sync "To" so the range remains valid
                this.state.filters.date_to = value;
            } else if (name === "date_to" && this.state.filters.date_to < this.state.filters.date_from) {
                // When "To" is pulled before "From", automatically sync "From"
                this.state.filters.date_from = value;
            }
        }
        this.loadReport();
    }

    onPatientInput(ev) {
        this.state.filters.patient = ev.target.value;
        this.debouncedReload();
    }

    resetFilters() {
        this.state.filters = this.emptyFilters();
        this.loadReport();
    }

    // ── Drill-down ──────────────────────────────────────────────────────── //

    /** Rows under `row`, i.e. every following row deeper than it. */
    descendantCount(index) {
        const level = this.state.rows[index].level;
        let count = 0;
        while (
            index + count + 1 < this.state.rows.length &&
            this.state.rows[index + count + 1].level > level
        ) {
            count++;
        }
        return count;
    }

    collapse(index) {
        const row = this.state.rows[index];
        const count = this.descendantCount(index);
        for (const hidden of this.state.rows.slice(index + 1, index + 1 + count)) {
            hidden.expanded = false;
        }
        this.state.rows.splice(index + 1, count);
        row.expanded = false;
    }

    async toggleRow(row) {
        if (!row.is_group) {
            this.openRecord(row);
            return;
        }
        const index = this.state.rows.indexOf(row);
        if (index === -1) {
            return;
        }
        if (row.expanded) {
            this.collapse(index);
            return;
        }
        if (!row.children) {
            row.loading = true;
            try {
                const result = await this.orm.call(MODEL, "get_drilldown", [
                    this.state.reportType,
                    this.filtersPayload,
                    row.path,
                ]);
                row.children = result.rows.map((child) => this.decorate(child, row.path));
                this.state.truncated = this.state.truncated || result.truncated;
            } catch (error) {
                this.notification.add(error.message || _t("Failed to open this group."), {
                    type: "danger",
                });
                return;
            } finally {
                row.loading = false;
            }
        }
        row.expanded = true;
        this.state.rows.splice(this.state.rows.indexOf(row) + 1, 0, ...row.children);
    }

    /** Rebuild the hierarchy from the flat, already-ordered rows of get_tree.
     *
     *  Each row keeps the children it was given, so a branch closed after an
     *  "Expand all" reopens from what is already here instead of asking again.
     */
    buildTree(flatRows) {
        const open = [];
        const rows = [];
        for (const raw of flatRows) {
            const row = {
                ...raw,
                key: ++this.rowKey,
                expanded: raw.is_group,
                loading: false,
                children: raw.is_group ? [] : null,
            };
            while (open.length && open[open.length - 1].level >= row.level) {
                open.pop();
            }
            if (open.length) {
                open[open.length - 1].children.push(row);
            }
            if (row.is_group) {
                open.push(row);
            }
            rows.push(row);
        }
        return rows;
    }

    async expandAll() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.loading = true;
        try {
            const result = await this.orm.call(MODEL, "get_tree", [
                this.state.reportType,
                this.filtersPayload,
            ]);
            this.state.rows = this.buildTree(result.rows);
            this.state.truncated = result.truncated;
        } catch (error) {
            this.notification.add(error.message || _t("Failed to expand the report."), {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
            this.state.busy = false;
        }
    }

    /** Back to the outermost level; what was already fetched stays cached. */
    collapseAll() {
        for (const row of this.state.rows) {
            row.expanded = false;
        }
        this.state.rows = this.state.rows.filter((row) => row.level === 0);
    }

    get hasExpandedRows() {
        return this.state.rows.some((row) => row.expanded);
    }

    openRecord(row) {
        if (!row.id || !this.state.resModel) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: this.state.resModel,
            res_id: row.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    // ── Printing ────────────────────────────────────────────────────────── //

    async runPrintAction(method) {
        if (this.state.busy) {
            return;
        }
        if (!this.state.totals.count) {
            this.notification.add(_t("No records match the selected filters."), {
                type: "warning",
            });
            return;
        }
        this.state.busy = true;
        try {
            const action = await this.orm.call(MODEL, method, [
                this.state.reportType,
                this.filtersPayload,
            ]);
            await this.action.doAction(action);
        } catch (error) {
            const message = (error.data && error.data.message) || error.message || _t("Failed to execute report action.");
            this.notification.add(message, {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    printPdf() {
        return this.runPrintAction("action_print_pdf");
    }

    exportXlsx() {
        return this.runPrintAction("action_export_xlsx");
    }
}

registry.category("actions").add("medico_hospital_management.HospitalReportBoard", HospitalReportBoard);
