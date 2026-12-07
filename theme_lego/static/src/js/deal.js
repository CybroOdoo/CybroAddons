/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";
import { renderToFragment } from "@web/core/utils/render";

/** "Deals of the week" snippet: products come from /get_deal_of_the_week. */
export class LegoDealWeek extends Interaction {
    static selector = ".lego_week_deals_main_section";

    async willStart() {
        try {
            this.result = await this.waitFor(rpc("/get_deal_of_the_week", {}));
        } catch {
            this.result = null;
        }
    }

    start() {
        if (!this.result) {
            return;
        }
        const previousChildren = [...this.el.childNodes];
        this.el.replaceChildren(
            renderToFragment("theme_lego.lego_deals", { result: this.result })
        );
        this.registerCleanup(() => this.el.replaceChildren(...previousChildren));
    }
}

registry.category("public.interactions").add("theme_lego.deal_week", LegoDealWeek);
