/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class CarouselDashboard extends Interaction {
    static selector = ".s_carousel_template";

    async willStart() {
        const data = await this.waitFor(
            rpc("/get_dashboard_carousel", {})
        );

        if (data) {
            this.el.innerHTML = data;
        }
    }
}

registry
    .category("public.interactions")
    .add("all_in_one_website_kit.caroursel", CarouselDashboard);
