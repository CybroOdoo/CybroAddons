/**
 * Aivy walkthrough: builds the stage rail from the stage titles and
 * highlights the stage being read.
 *
 * The rail title is the "Rail Title" builder option (data-rail-title).
 * Clicking a stage in the rail scrolls to it.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AivyWalkthrough extends Interaction {
    static selector = ".s_aivy_walkthrough";
    dynamicContent = {
        ".s_aivy_walkthrough_link": {
            "t-on-click": this.onLinkClick,
            "t-att-class": (el) => ({ active: Number(el.dataset.index) === this.currentIndex }),
        },
    };

    setup() {
        this.railEl = this.el.querySelector(".s_aivy_walkthrough_rail");
        this.stepEls = [...this.el.querySelectorAll(".s_aivy_walkthrough_step")];
        this.currentIndex = 0;
    }

    start() {
        if (!this.railEl || !this.stepEls.length) {
            return;
        }
        const stages = this.stepEls.map((stepEl, index) => ({
            index,
            number: String(index + 1).padStart(2, "0"),
            title: stepEl.querySelector("h3")?.textContent.trim() || "",
        }));
        this.renderAt(
            "theme_aivy.WalkthroughRail",
            { title: this.el.dataset.railTitle || "", stages },
            this.railEl
        );
        const observer = new IntersectionObserver(
            (entries) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        this.currentIndex = this.stepEls.indexOf(entry.target);
                    }
                }
                // Above the first stage, the rail stays on the first stage.
                if (this.stepEls[0].getBoundingClientRect().top > window.innerHeight * 0.4) {
                    this.currentIndex = 0;
                }
                this.updateContent();
            },
            { rootMargin: "-25% 0px -60% 0px" }
        );
        for (const stepEl of this.stepEls) {
            observer.observe(stepEl);
        }
        this.registerCleanup(() => observer.disconnect());
    }

    /**
     * @param {MouseEvent} ev
     */
    onLinkClick(ev) {
        const stepEl = this.stepEls[Number(ev.currentTarget.dataset.index)];
        if (stepEl) {
            const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            stepEl.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
        }
    }
}

registry.category("public.interactions").add("theme_aivy.walkthrough", AivyWalkthrough);
