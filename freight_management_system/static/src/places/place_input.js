import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const KIND_ICONS = {
    airport: "flight",
    port: "directions_boat",
    rail: "train",
    area: "map",
    address: "location_on",
    poi: "location_on",
};

/**
 * Route place search (OpenStreetMap Nominatim through the server, see
 * res_partner_places.py). Free text always works: typing clears the linked
 * place, picking a suggestion links it.
 *
 * Props: value (text), place (object|false), placeholder, readonly,
 *        inputClass, onChange(text, place)
 */
export class PlaceInput extends Component {
    static template = "freight_management_system.PlaceInput";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ term: null, open: false, results: [], loading: false, error: false, active: -1 });
        // Nominatim allows one request a second: wait for the typing to stop
        this.search = useDebounced(() => this.fetch(), 500);
    }

    get text() {
        return this.state.term ?? this.props.value ?? "";
    }

    get searchable() {
        return (this.state.term || "").trim().length >= 3;
    }

    kindIcon(kind) {
        return KIND_ICONS[kind] || KIND_ICONS.address;
    }

    async fetch() {
        const term = this.state.term || "";
        if (term.trim().length < 3) {
            this.state.results = [];
            this.state.loading = false;
            return;
        }
        this.state.loading = true;
        const seq = (this.seq = (this.seq || 0) + 1);
        let result;
        try {
            result = await this.orm.silent.call("res.partner", "freight_search_places", [term]);
        } catch {
            result = { places: [], error: true };
        }
        if (seq !== this.seq || term !== this.state.term) {
            return; // a newer search is on its way: an older, slower reply must not overwrite it
        }
        this.state.results = result.places;
        this.state.error = result.error;
        this.state.active = result.places.length ? 0 : -1;
        this.state.loading = false;
    }

    onFocus() {
        this.state.term = this.props.value || "";
        this.state.open = true;
        if (this.searchable && !this.props.place) {
            this.search();
        }
    }

    onInput(ev) {
        this.state.term = ev.target.value;
        this.state.open = true;
        this.state.loading = this.searchable;
        this.props.onChange(this.state.term, false);
        this.search();
    }

    onKeydown(ev) {
        const count = this.state.results.length;
        if (ev.key === "ArrowDown" && count) {
            this.state.active = (this.state.active + 1) % count;
            ev.preventDefault();
        } else if (ev.key === "ArrowUp" && count) {
            this.state.active = (this.state.active - 1 + count) % count;
            ev.preventDefault();
        } else if (ev.key === "Enter" && this.state.open && this.state.active >= 0 && count) {
            this.select(this.state.results[this.state.active]);
            ev.preventDefault();
        } else if (ev.key === "Escape") {
            this.state.open = false;
        }
    }

    onBlur() {
        // let a click on a suggestion land first
        setTimeout(() => {
            this.state.open = false;
            this.state.term = null;
        }, 180);
    }

    select(place) {
        this.state.open = false;
        this.state.term = null;
        this.state.results = [];
        this.props.onChange(place.label, place);
    }
}

/** Char field widget: `<field name="freight_origin" widget="freight_place" options="{'place_field': 'freight_origin_place'}"/>` */
export class FreightPlaceField extends Component {
    static template = "freight_management_system.FreightPlaceField";
    static components = { PlaceInput };
    props = useProps({
        ...standardFieldProps,
        placeField: t.string().optional(),
        placeholder: t.string().optional(),
    });

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    get place() {
        return (this.props.placeField && this.props.record.data[this.props.placeField]) || false;
    }

    onChange(text, place) {
        const changes = { [this.props.name]: text };
        if (this.props.placeField) {
            changes[this.props.placeField] = place || false;
        }
        this.props.record.update(changes);
    }
}

registry.category("fields").add("freight_place", {
    component: FreightPlaceField,
    supportedTypes: ["char"],
    fieldDependencies: ({ options }) => (options.place_field ? [{ name: options.place_field, type: "json", readonly: false }] : []),
    extractProps: ({ options, placeholder }) => ({ placeField: options.place_field, placeholder }),
});
