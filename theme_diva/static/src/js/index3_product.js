/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/** "Sustainable essentials" section: opens/closes the slide-out checkout panel. */
export class DivaSustainableProduct extends Interaction {
    static selector = ".sustainable_product";
    dynamicContent = {
        ".btn_demo": { "t-on-click": this.onOpenModal },
        ".modal .close": { "t-on-click": this.onCloseModal },
    };

    get modalEl() {
        return this.el.querySelector("#payModal");
    }

    onOpenModal() {
        if (this.modalEl) {
            this.modalEl.style.display = "block";
        }
    }

    onCloseModal() {
        if (this.modalEl) {
            this.modalEl.style.display = "none";
        }
    }
}

registry.category("public.interactions").add("theme_diva.sustainable_product", DivaSustainableProduct);
