/**
 * Nestora materials ticker.
 *
 * Repeats the items of the track so the CSS marquee loops without a gap. The
 * clones are removed when the interaction stops, so they are never saved by
 * the website builder. `data-speed` is the seconds of one loop.
 */
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class NestoraTicker extends Interaction {
    static selector = ".s_nestora_ticker";

    start() {
        const trackEl = this.el.querySelector(".o_nestora_ticker_track");
        if (!trackEl) {
            return;
        }
        trackEl.style.animationDuration = `${parseInt(this.el.dataset.speed) || 42}s`;
        this.registerCleanup(() => trackEl.style.removeProperty("animation-duration"));
        for (const itemEl of [...trackEl.children]) {
            const cloneEl = itemEl.cloneNode(true);
            cloneEl.setAttribute("aria-hidden", "true");
            this.insert(cloneEl, trackEl);
        }
    }
}

registry.category("public.interactions").add("theme_nestora_home_decor.ticker", NestoraTicker);
