/**
 * Framely brand marquee.
 *
 * Duplicates the brand cards so the scrolling track can loop seamlessly, then
 * starts the CSS animation. The copies are removed when the interaction stops,
 * so they are never saved by the website builder.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class BrandsMarquee extends Interaction {
    static selector = ".s_framely_brands_track";
    dynamicContent = {
        _root: {
            "t-att-class": () => ({ o_framely_marquee_running: this.isRunning }),
        },
    };

    setup() {
        this.isRunning = false;
    }

    start() {
        const cards = [...this.el.children];
        if (!cards.length) {
            return;
        }
        for (const card of cards) {
            const copy = card.cloneNode(true);
            copy.setAttribute("aria-hidden", "true");
            this.insert(copy, this.el);
        }
        this.isRunning = true;
        this.updateContent();
    }
}

registry.category("public.interactions").add("theme_framely.brands_marquee", BrandsMarquee);
