/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class RozzOdometer extends Interaction {
    static selector = ".counter-area";

    start() {
        if (
            this.el.isContentEditable ||
            this.el.closest("[contenteditable='true']") ||
            document.body.classList.contains("editor_enable")
        ) {
            return;
        }

        this._onScroll = () => {
            const rect = this.el.getBoundingClientRect();
            const viewportHeight = window.innerHeight || document.documentElement.clientHeight;
            if (rect.bottom > 0 && rect.top < viewportHeight) {
                this.el.classList.add("rozz-counter-animate");
            }
        };

        window.addEventListener("scroll", this._onScroll, { passive: true });
        this._onScroll();
    }

    destroy() {
        if (this._onScroll) {
            window.removeEventListener("scroll", this._onScroll);
        }
        this.el.classList.remove("rozz-counter-animate");
        super.destroy();
    }
}

registry
    .category("public.interactions")
    .add("cts_theme_rozz.odometer", RozzOdometer);
