/**
 * Aivy scroll to top: shows the button of the website once the visitor has
 * scrolled past the first screen.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const SCROLL_THRESHOLD = 600;

export class AivyToTop extends Interaction {
    static selector = "#o_footer_scrolltop";
    dynamicContent = {
        _window: { "t-on-scroll": this.onScroll },
        _root: { "t-att-class": () => ({ o_aivy_to_top_visible: this.isVisible }) },
    };

    setup() {
        this.isVisible = false;
    }

    start() {
        this.onScroll();
        this.updateContent();
    }

    onScroll() {
        this.isVisible = document.scrollingElement.scrollTop > SCROLL_THRESHOLD;
    }
}

registry.category("public.interactions").add("theme_aivy.to_top", AivyToTop);
