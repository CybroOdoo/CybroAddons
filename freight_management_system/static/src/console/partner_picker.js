import { Component, proxy, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";

/**
 * Lightweight partner search/create field for the freight console.
 * Typing "Name, City" and choosing "Create" creates a res.partner with a city.
 */
export class PartnerPicker extends Component {
    static template = "freight_management_system.PartnerPicker";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ term: "", open: false, results: [], loading: false });
        this.search = useDebounced(() => this.fetch(), 220);
    }

    get kind() {
        return this.props.kind || "any";
    }

    get label() {
        const v = this.props.value;
        if (!v) {
            return "";
        }
        return v.city && !v.display_name.includes(v.city) ? `${v.display_name} · ${v.city}` : v.display_name;
    }

    async fetch() {
        this.state.loading = true;
        this.state.results = await this.orm.call("stock.picking", "freight_console_search_partners", [
            this.state.term,
            this.kind,
        ], { scope: this.props.scope || null });
        this.state.loading = false;
    }

    onFocus() {
        this.state.open = true;
        this.state.term = "";
        this.fetch();
    }

    onInput(ev) {
        this.state.term = ev.target.value;
        this.state.open = true;
        this.search();
    }

    onBlur() {
        // let a click on an option land first
        setTimeout(() => {
            this.state.open = false;
        }, 180);
    }

    select(partner) {
        this.state.open = false;
        this.props.onChange(partner);
    }

    async create() {
        const partner = await this.orm.call("stock.picking", "freight_console_create_partner", [
            this.state.term,
            this.kind,
        ]);
        this.select(partner);
    }

    clear() {
        this.props.onChange(false);
    }
}
