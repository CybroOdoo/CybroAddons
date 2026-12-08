/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";

/** "View Service Products" snippet: service products come from /get_service_product. */
export class AutoflyServiceProducts extends Interaction {
    static selector = ".theme_autofly-service-products";

    async willStart() {
        try {
            this.products = await this.waitFor(rpc("/get_service_product"));
        } catch {
            this.products = null;
        }
    }

    start() {
        if (!this.products) {
            return;
        }
        const placeholder = this.el.querySelector(".alert-info");
        if (placeholder) {
            placeholder.classList.add("d-none");
            this.registerCleanup(() => placeholder.classList.remove("d-none"));
        }
        this.renderAt(
            "theme_autofly.service_products",
            { hot_deals: this.products },
            this.el.querySelector(".theme_autofly_product_service") || this.el
        );
    }
}

registry
    .category("public.interactions")
    .add("theme_autofly.service_products", AutoflyServiceProducts);
