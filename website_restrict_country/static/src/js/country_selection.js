/** @odoo-module **/
/**
 * Frontend widgets for the Website Restrict Country module.
 *
 * - countrySelection: lets a visitor pick a country from the header dropdown.
 *   The selected country is sent to the `/website/countries` controller, which
 *   stores it in the visitor's session and returns the re-rendered selection
 *   menu.
 * - buyNowRestricted: handles the red "Buy now" button shown when a product is
 *   not available in the selected country, showing the restriction message as
 *   a warning notification instead of starting a purchase.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class CountrySelection extends Interaction {
    static selector = ".js_countrymenu";

    dynamicContent = {
        ".js_countries": {
            "t-on-click": this.onClickChangeCountry,
        },
    };

    async onClickChangeCountry(ev) {
        ev.preventDefault();

        const countryId = ev.currentTarget.dataset.country_id;

        const result = await rpc("/website/countries", {
            country_id: countryId,
        });

        this.el.innerHTML = result;
        window.location.reload();
    }
}

export class BuyNowRestricted extends Interaction {
    static selector = ".js_buy_now_restricted";

    setup() {
        this.notification = this.services.notification;
    }

    dynamicContent = {
        _root: {
            "t-on-click": this.onClickRestricted,
        },
    };

    onClickRestricted(ev) {
        ev.preventDefault();

        this.notification.add(this.el.dataset.message, {
            type: "warning",
        });
    }
}

registry
    .category("public.interactions")
    .add("website_restrict_country.country_selection", CountrySelection);

registry
    .category("public.interactions")
    .add(
        "website_restrict_country.buy_now_restricted",
        BuyNowRestricted
    );