import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ThemeIndex extends Interaction {
    static selector = "#wrapwrap:has(.header_modern_light)";
    dynamicContent = {
        _document: {
            "t-on-scroll": this.onScroll,
        },
        _root: {
            "t-on-scroll": this.onScroll,
        },
        ".navigation": {
            "t-att-class": () => ({
                fadeInDown: this.isScrolled,
                bg_white: this.isScrolled,
                b_shadow: this.isScrolled,
            }),
        },
    };

    setup() {
        this.isScrolled = false;
    }

    start() {
        this.onScroll();
    }

    onScroll() {
        this.isScrolled = Math.max(
            this.el.scrollTop,
            document.scrollingElement?.scrollTop || 0
        ) >= 100;
    }
}

registry.category("public.interactions").add("theme_levelup.index", ThemeIndex);
