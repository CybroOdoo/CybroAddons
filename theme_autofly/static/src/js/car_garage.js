/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";

/** "View Garage" snippet: garages and car types come from /get_garage_car. */
export class AutoflyCarGarage extends Interaction {
    static selector = ".car_garage_main_section";

    async willStart() {
        try {
            this.garageData = await this.waitFor(rpc("/get_garage_car", {}));
        } catch {
            this.garageData = null;
        }
    }

    start() {
        if (!this.garageData) {
            return;
        }
        const placeholder = this.el.querySelector(".alert-info");
        if (placeholder) {
            placeholder.classList.add("d-none");
            this.registerCleanup(() => placeholder.classList.remove("d-none"));
        }
        this.renderAt(
            "theme_autofly.portfolio_garage_page",
            {
                car_garages: this.garageData.car_garages,
                car_types: this.garageData.car_types,
            },
            this.el.querySelector(".dynamic_snippet_garage_section") || this.el
        );
    }
}

registry.category("public.interactions").add("theme_autofly.car_garage", AutoflyCarGarage);
