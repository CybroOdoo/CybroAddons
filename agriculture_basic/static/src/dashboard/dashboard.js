import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { formatFloat, formatInteger, formatMonetary } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/** A titled list of horizontal bars: every bar carries its own label and value. */
export class DashboardBars extends Component {
    static template = "agriculture_basic.DashboardBars";
    props = useProps();

    get max() {
        return Math.max(...this.props.rows.map((row) => row.value), 0);
    }

    width(row) {
        return this.max > 0 ? (100 * Math.max(row.value, 0)) / this.max : 0;
    }
}

/** A figure with its title and a coloured icon; what stands inside the tag is shown below the figure. */
export class DashboardCard extends Component {
    static template = "agriculture_basic.DashboardCard";
    props = useProps();
}

/** What the dashboards share: loading the figures, the filters at the top and the number formats. */
export class AgricultureDashboard extends Component {
    static template = "";
    static components = { Layout, DashboardBars, DashboardCard };
    static model = "";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ data: null });
        this.request = 0;
        this.filters = this.getDefaultFilters();
        onWillStart(() => this.load());
    }

    /** Keyword arguments of get_data() on the server. */
    getDefaultFilters() {
        return { farm_id: false, plot_id: false, crop_id: false, crop_type: false, period: "year", date: false };
    }

    async load(filters = {}) {
        this.filters = { ...this.filters, ...filters };
        const request = ++this.request;
        const data = await this.orm.call(this.constructor.model, "get_data", [], this.filters);
        // a slower answer to an earlier choice must not replace a newer one
        if (request === this.request) {
            this.state.data = data;
        }
    }

    get data() {
        return this.state.data;
    }

    /** A plot belongs to its farm, so another farm starts again with every plot. */
    onChangeFarm(ev) {
        return this.load({ farm_id: parseInt(ev.target.value) || false, plot_id: false });
    }

    onChangePlot(ev) {
        return this.load({ plot_id: parseInt(ev.target.value) || false });
    }

    onChangeCrop(ev) {
        return this.load({ crop_id: parseInt(ev.target.value) || false });
    }

    onChangeCropType(ev) {
        return this.load({ crop_type: ev.target.value || false, crop_id: false });
    }

    /** Without a date the server shows the month, quarter or year of today. */
    onChangePeriod(ev) {
        return this.load({ period: ev.target.value, date: false });
    }

    onMovePeriod(date) {
        return this.load({ date });
    }

    onResetFilters() {
        return this.load(this.getDefaultFilters());
    }

    get isFiltered() {
        const { farm_id, plot_id, crop_id, crop_type, period } = this.data;
        return Boolean(farm_id || plot_id || crop_id || crop_type || period.key !== "year" || !period.is_current);
    }

    integer(value) {
        return formatInteger(value);
    }

    float(value) {
        return formatFloat(value, { digits: [16, 2] });
    }

    money(value) {
        return formatMonetary(value, { currencyId: this.data.currency_id });
    }
}
