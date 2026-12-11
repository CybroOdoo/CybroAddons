/**
 * Counts the figures of the OdoNova stats block up when it scrolls into view.
 * The figure typed in the builder is the final value, so the block stays
 * readable without JavaScript. Blocks saved with 19.0 keep their value in a
 * data-target attribute.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const DURATION = 1200;

export class OdoNovaStats extends Interaction {
    static selector = ".s_odonova_stats_clients";

    setup() {
        this.counters = [...this.el.querySelectorAll(".o_odonova_stat_value, .odonova-stat-number[data-target]")]
            .map((el) => {
                const text = el.dataset.target || el.textContent;
                const [, number, suffix] = text.trim().match(/^(\d+)(\D*)$/) || [];
                return { el, text, target: Number(number), suffix };
            })
            .filter((counter) => Number.isFinite(counter.target));
        this.registerCleanup(() => this.restore());
    }

    start() {
        this.restore();
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            return;
        }
        const observer = new IntersectionObserver(
            (entries) => {
                if (entries.some((entry) => entry.isIntersecting)) {
                    observer.disconnect();
                    this.countUp();
                }
            },
            { threshold: 0.5 }
        );
        observer.observe(this.el);
        this.registerCleanup(() => observer.disconnect());
    }

    restore() {
        for (const counter of this.counters) {
            counter.el.textContent = counter.text;
        }
    }

    countUp() {
        const startTime = performance.now();
        const frame = () => {
            const progress = Math.min((performance.now() - startTime) / DURATION, 1);
            if (progress === 1) {
                this.restore();
                return;
            }
            for (const counter of this.counters) {
                counter.el.textContent = `${Math.round(counter.target * progress)}${counter.suffix}`;
            }
            this.waitForAnimationFrame(frame);
        };
        this.waitForAnimationFrame(frame);
    }
}

registry.category("public.interactions").add("theme_odonova.stats", OdoNovaStats);
