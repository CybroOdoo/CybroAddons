/**
 * Aivy marquee: endless horizontal scroll of the hero image strip and of the
 * service ticker.
 *
 * The items are cloned until the track is wide enough to loop seamlessly,
 * then the CSS animation moves the track by the width of one set of items.
 * The loop duration comes from the "Speed" builder option (data-speed, in
 * seconds); direction and pause on hover are classes set by the options.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AivyMarquee extends Interaction {
    static selector = ".s_aivy_marquee";
    dynamicContent = {
        _root: {
            "t-att-class": () => ({ s_aivy_marquee_ready: this.hasLoopCopies }),
            "t-att-style": () => ({
                "--s-aivy-marquee-duration": `${this.duration}s`,
                "--s-aivy-marquee-shift": `${-this.shift}px`,
            }),
        },
        _window: {
            "t-on-resize": this.debounced(this.onResize, 200),
        },
    };

    setup() {
        this.trackEl = this.el.querySelector(".s_aivy_marquee_track");
        this.cloneEls = [];
        this.hasLoopCopies = false;
        this.shift = 0;
        const speed = parseFloat(this.el.dataset.speed);
        this.duration = speed > 0 ? speed : 30;
    }

    start() {
        this.layout();
    }

    destroy() {
        this.removeClones();
    }

    /**
     * Rebuilds the clones when the available width changes.
     */
    onResize() {
        this.layout();
    }

    /**
     * Removes the clones added by the previous layout.
     */
    removeClones() {
        for (const cloneEl of this.cloneEls) {
            cloneEl.remove();
        }
        this.cloneEls = [];
    }

    /**
     * Clones the items so that the track always covers the visible width
     * plus one full set, which is the distance travelled by one loop.
     */
    layout() {
        if (!this.trackEl) {
            return;
        }
        this.removeClones();
        const itemEls = [...this.trackEl.children];
        const gap = parseFloat(getComputedStyle(this.trackEl).columnGap) || 0;
        const setWidth = this.trackEl.scrollWidth + gap;
        if (!itemEls.length || setWidth <= gap) {
            this.hasLoopCopies = false;
            this.updateContent();
            return;
        }
        const copies = Math.min(Math.max(1, Math.ceil(this.el.offsetWidth / setWidth)), 20);
        for (let copy = 0; copy < copies; copy++) {
            for (const itemEl of itemEls) {
                const cloneEl = itemEl.cloneNode(true);
                cloneEl.classList.add("s_aivy_marquee_clone");
                cloneEl.setAttribute("aria-hidden", "true");
                this.insert(cloneEl, this.trackEl);
                this.cloneEls.push(cloneEl);
            }
        }
        this.shift = setWidth;
        this.hasLoopCopies = true;
        this.updateContent();
    }
}

registry.category("public.interactions").add("theme_aivy.marquee", AivyMarquee);
