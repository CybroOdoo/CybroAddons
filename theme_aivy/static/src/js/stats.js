/**
 * Aivy stats: counts each figure up from zero when the section scrolls into
 * view.
 *
 * The figure typed in the builder is the final value, so the content stays
 * readable without JavaScript. The count duration is the "Count Duration"
 * builder option (data-duration, in milliseconds) and the animation can be
 * turned off with the "Count Up" option.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AivyStats extends Interaction {
    static selector = ".s_aivy_stats:not(.s_aivy_stats_static)";

    setup() {
        const duration = parseInt(this.el.dataset.duration, 10);
        this.duration = duration > 0 ? duration : 1500;
        this.counters = [...this.el.querySelectorAll(".s_aivy_stat_value")]
            .map((el) => ({ el, text: el.textContent, target: parseInt(el.textContent, 10) }))
            .filter((counter) => Number.isFinite(counter.target));
        this.registerCleanup(() => {
            for (const counter of this.counters) {
                counter.el.textContent = counter.text;
            }
        });
    }

    start() {
        if (!this.counters.length || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            return;
        }
        for (const counter of this.counters) {
            counter.el.textContent = "0";
        }
        const observer = new IntersectionObserver(
            (entries) => {
                if (entries.some((entry) => entry.isIntersecting)) {
                    observer.disconnect();
                    this.countUp();
                }
            },
            { threshold: 0.4 }
        );
        observer.observe(this.el);
        this.registerCleanup(() => observer.disconnect());
    }

    /**
     * Animates every figure to its value with an ease-out curve.
     */
    countUp() {
        const startTime = performance.now();
        const frame = () => {
            const progress = Math.min((performance.now() - startTime) / this.duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            for (const counter of this.counters) {
                counter.el.textContent = String(Math.round(counter.target * eased));
            }
            if (progress < 1) {
                this.waitForAnimationFrame(frame);
            } else {
                for (const counter of this.counters) {
                    counter.el.textContent = counter.text;
                }
            }
        };
        this.waitForAnimationFrame(frame);
    }
}

registry.category("public.interactions").add("theme_aivy.stats", AivyStats);
