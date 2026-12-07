/**
 * Aivy accordion: opens and closes the panels of the services and FAQ
 * accordions.
 *
 * With the "Behavior" builder option set to "One at a time" (data-mode
 * "single"), opening a panel closes the others; with "Several at once"
 * (data-mode "multiple") panels open independently. The panels expanded on
 * page load are the items with the "Expanded" option.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AivyAccordion extends Interaction {
    static selector = ".s_aivy_accordion";
    dynamicContent = {
        ".s_aivy_accordion_head": {
            "t-on-click": this.onHeadClick,
            "t-on-keydown": this.onHeadKeydown,
            "t-att-aria-expanded": (el) => String(this.openItems.has(el.closest(".s_aivy_accordion_item"))),
        },
        ".s_aivy_accordion_item": {
            "t-att-class": (el) => ({ s_aivy_accordion_open: this.openItems.has(el) }),
        },
    };

    setup() {
        this.isSingle = this.el.dataset.mode !== "multiple";
        this.openItems = new Set(this.el.querySelectorAll(".s_aivy_accordion_item.s_aivy_accordion_open"));
    }

    /**
     * @param {MouseEvent} ev
     */
    onHeadClick(ev) {
        this.toggle(ev.currentTarget.closest(".s_aivy_accordion_item"));
    }

    /**
     * Opens or closes the panel with the Enter and Space keys.
     *
     * @param {KeyboardEvent} ev
     */
    onHeadKeydown(ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.toggle(ev.currentTarget.closest(".s_aivy_accordion_item"));
        }
    }

    /**
     * @param {HTMLElement} itemEl
     */
    toggle(itemEl) {
        if (this.openItems.has(itemEl)) {
            this.openItems.delete(itemEl);
            return;
        }
        if (this.isSingle) {
            this.openItems.clear();
        }
        this.openItems.add(itemEl);
    }
}

registry.category("public.interactions").add("theme_aivy.accordion", AivyAccordion);
