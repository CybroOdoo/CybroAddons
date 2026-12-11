/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

class InterioroFaq extends Interaction {
    static selector = ".itr-faq";

    dynamicContent = {
        ".itr-faq-btn": {
            "t-on-click.prevent": this._onToggle,
        },
    };

    _onToggle(ev) {
        const button = ev.currentTarget;
        const item = button.closest(".itr-faq-item");
        const wasActive = item.classList.contains("active");

        for (const faqItem of this.el.querySelectorAll(".itr-faq-item")) {
            faqItem.classList.remove("active");
            faqItem.querySelector(".itr-faq-btn")?.setAttribute("aria-expanded", "false");
        }

        if (!wasActive) {
            item.classList.add("active");
            button.setAttribute("aria-expanded", "true");
        }
    }
}

registry.category("public.interactions").add("theme_interioro.faq", InterioroFaq);
