/**
 * Framely promo strip.
 *
 * Hides the promotional strip above the header when the visitor dismisses it
 * and keeps it hidden for the rest of the browsing session.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";

const STORAGE_KEY = "theme_framely.promo_dismissed";

export class PromoStrip extends Interaction {
    static selector = ".s_framely_promo";
    dynamicContent = {
        _root: {
            "t-att-class": () => ({ "d-none": this.isDismissed }),
        },
        ".s_framely_promo_close": {
            "t-on-click": this.onCloseClick,
        },
    };

    setup() {
        this.isDismissed = browser.sessionStorage.getItem(STORAGE_KEY) === "1";
    }

    /**
     * Hide the strip and remember the choice for the session.
     */
    onCloseClick() {
        this.isDismissed = true;
        browser.sessionStorage.setItem(STORAGE_KEY, "1");
    }
}

registry.category("public.interactions").add("theme_framely.promo_strip", PromoStrip);
