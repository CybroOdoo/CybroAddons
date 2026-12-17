import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class FlynovaListingFilterWidget extends Interaction {
    static selector = ".flynova-listing-filter";
    dynamicContent = {
        "select": { "t-on-change": this._onSelectChange },
        'input[type="date"]': { "t-on-change": this._onCheckboxChange },
        'input[type="checkbox"]': { "t-on-change": this._onCheckboxChange },
        'input[type="range"]': {
            "t-on-input": this._onRangeInput,
            "t-on-change": this._onRangeChange,
        },
    };

    start() {
        const range = this.el.querySelector('input[type="range"][name="max_price"]');
        const display = this.el.querySelector(".flynova-price-display");
        if (range && display) {
            display.textContent = range.value;
        }
    }

    _onSelectChange() {
        this.el.submit();
    }

    _onRangeInput(ev) {
        const display = this.el.querySelector(".flynova-price-display");
        if (display) {
            display.textContent = ev.currentTarget.value;
        }
    }

    _onRangeChange() {
        this.el.submit();
    }

    _onCheckboxChange() {
        const action = this.el.getAttribute("action") || window.location.pathname;
        const url = new URL(window.location.origin + action);

        this.el.querySelectorAll("select[name]").forEach((sel) => {
            url.searchParams.set(sel.name, sel.value);
        });
        this.el.querySelectorAll('input[type="date"][name]').forEach((inp) => {
            if (inp.value) {
                url.searchParams.set(inp.name, inp.value);
            }
        });
        this.el.querySelectorAll('input[type="range"][name]').forEach((inp) => {
            url.searchParams.set(inp.name, inp.value);
        });

        const groups = {};
        this.el.querySelectorAll('input[type="checkbox"][name]:checked').forEach((cb) => {
            (groups[cb.name] = groups[cb.name] || []).push(cb.value);
        });
        Object.entries(groups).forEach(([name, vals]) => {
            url.searchParams.set(name, vals.join(","));
        });

        window.location.href = url.toString();
    }
}

registry.category("public.interactions").add("theme_flynova.listing_filter", FlynovaListingFilterWidget);
