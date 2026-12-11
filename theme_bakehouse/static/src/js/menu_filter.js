import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

/**
 * Menu page category filter.
 *
 * Ported from the design's initMenuFilter(): the chocolate pill slides to the
 * pressed button and the cards animate out and back in, staggered in reading
 * order. Without this the "All" button is invisible, because the pill it sits
 * on has its width set here.
 */
export class BakehouseMenuFilter extends Interaction {
    static selector = ".menu-filter";

    setup() {
        this.track = this.el.querySelector(".filter-track");
        this.pill = this.el.querySelector(".filter-pill");
        this.buttons = [...this.el.querySelectorAll(".filter-btn")];
        this.items = [...document.querySelectorAll(".menu-item")];
        this.timer = null;
        this.alive = true;
        this.reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }

    start() {
        if (!this.track || !this.pill || !this.buttons.length) {
            return;
        }
        for (const btn of this.buttons) {
            this.addListener(btn, "click", () => this.onClick(btn));
        }
        this.addListener(window, "resize", () => this.movePill(this.current()));
        this.movePill(this.current());

        // Web fonts change button widths, so re-measure once they land.
        if (document.fonts && document.fonts.ready) {
            document.fonts.ready.then(() => {
                if (this.alive) {
                    this.movePill(this.current());
                }
            });
        }
        this.registerCleanup(() => {
            this.alive = false;
            clearTimeout(this.timer);
        });
    }

    current() {
        return this.track.querySelector('[aria-pressed="true"]') || this.buttons[0];
    }

    movePill(btn) {
        if (!btn) {
            return;
        }
        this.pill.style.width = `${btn.offsetWidth}px`;
        this.pill.style.transform = `translateX(${btn.offsetLeft}px)`;
    }

    onClick(btn) {
        if (btn.getAttribute("aria-pressed") === "true") {
            return;
        }
        for (const b of this.buttons) {
            b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        }
        this.movePill(btn);
        btn.scrollIntoView({
            block: "nearest",
            inline: "center",
            behavior: this.reduceMotion ? "auto" : "smooth",
        });
        this.apply(btn.dataset.filter);
    }

    apply(filter) {
        const showing = this.items.filter(
            (item) => filter === "all" || (item.dataset.category || "").split(" ").includes(filter)
        );
        for (const item of this.items) {
            if (!showing.includes(item) && !item.hidden) {
                item.classList.remove("is-showing");
                item.classList.add("is-hiding");
            }
        }
        clearTimeout(this.timer);
        this.timer = setTimeout(() => {
            if (!this.alive) {
                return;
            }
            for (const item of this.items) {
                item.classList.remove("is-hiding");
                item.hidden = !showing.includes(item);
            }
            showing.forEach((item, i) => {
                item.classList.remove("is-showing");
                void item.offsetWidth; // restart the animation
                item.style.setProperty("--i", `${i * 0.06}s`);
                item.classList.add("is-showing", "is-visible");
            });
        }, this.reduceMotion ? 0 : 280);
    }
}

registry
    .category("public.interactions")
    .add("theme_bakehouse.menu_filter", BakehouseMenuFilter);
