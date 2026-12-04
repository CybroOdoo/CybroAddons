/**
 * TidyNest snippets.
 *
 * The hero photo slider, the pinned horizontal services gallery, the stacking
 * steps, the before and after slider, the reviews rotator (filled with the
 * testimonials of the website), the animated FAQ accordion and the contact
 * form touches of the TidyNest design. Every change made to the page is undone
 * when the interactions stop, so the edit mode only saves the snippet markup.
 */
import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { setElementContent } from "@web/core/utils/html";
import { Interaction } from "@web/public/interaction";

const clamp = (v, min = 0, max = 1) => Math.min(Math.max(v, min), max);
const pad = (n) => String(n).padStart(2, "0");
const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Hero: three photos with a card, pills and a counter that change together.
 */
export class TidyNestHero extends Interaction {
    static selector = ".s_tidynest_hero";

    setup() {
        this.stage = this.el.querySelector(".tn-hero-stage");
        this.groups = [".tn-hs-img", ".tn-hc-text", ".tn-hc-label", ".tn-hero-pill"].map((sel) =>
            [...this.el.querySelectorAll(sel)]);
        this.pills = this.groups[3];
        this.counter = this.el.querySelector(".tn-hc-count b");
        this.slide = 0;
    }

    start() {
        if (!this.stage || !this.groups[0].length) {
            return;
        }
        for (const pill of this.pills) {
            this.addListener(pill, "click", () => {
                this.show(Number(pill.dataset.slide));
                this.restart();
            });
        }
        let startX = null;
        const photo = this.el.querySelector(".tn-hero-photo");
        this.addListener(photo, "pointerdown", (ev) => (startX = ev.clientX));
        this.addListener(photo, "pointerup", (ev) => {
            if (startX === null) {
                return;
            }
            const dx = ev.clientX - startX;
            if (Math.abs(dx) > 50) {
                this.show(this.slide + (dx < 0 ? 1 : -1));
                this.restart();
            }
            startX = null;
        });
        this.registerCleanup(() => {
            clearInterval(this.timer);
            this.show(0);
        });
        this.restart();
    }

    show(index) {
        const total = this.groups[0].length;
        this.slide = (index + total) % total;
        for (const group of this.groups) {
            group.forEach((el, n) => el.classList.toggle("tn-is-active", n === this.slide));
        }
        this.pills.forEach((pill, n) => pill.setAttribute("aria-selected", String(n === this.slide)));
        if (this.counter) {
            this.counter.textContent = pad(this.slide + 1);
        }
    }

    restart() {
        clearInterval(this.timer);
        if (!prefersReducedMotion()) {
            this.timer = setInterval(() => this.show(this.slide + 1), 6000);
        }
    }
}

/**
 * Services: a pinned gallery that scrolls sideways while the page scrolls down,
 * a native swipe carousel on very short screens.
 */
export class TidyNestServices extends Interaction {
    static selector = ".s_tidynest_services_gallery";

    setup() {
        this.viewport = this.el.querySelector(".tn-hs-viewport");
        this.track = this.el.querySelector(".tn-hs-track");
        this.bar = this.el.querySelector(".tn-hs-bar span");
        this.count = this.el.querySelector(".tn-hs-count");
        this.images = [...this.el.querySelectorAll(".tn-svc:not(.tn-svc--split) .tn-svc-media > img:first-child")];
        this.pinned = false;
        this.distance = 0;
        this.shown = "";
        this.boxes = [];
    }

    start() {
        if (!this.track || !this.viewport) {
            return;
        }
        this.registerCleanup(() => this.reset());
        this.setupLayout();
        this.addListener(window, "scroll", this.update, { passive: true });
        this.addListener(window, "load", this.onResize);
        // The cards reach their final size after the first measure (fonts,
        // images): measure again so the pinned distance reaches the last card.
        if (window.ResizeObserver) {
            this.watcher = new ResizeObserver(() => {
                cancelAnimationFrame(this.watchFrame);
                this.watchFrame = requestAnimationFrame(() => this.onResize());
            });
            for (const child of this.track.children) {
                this.watcher.observe(child);
            }
            this.registerCleanup(() => this.watcher.disconnect());
        }
        let lastW = window.innerWidth;
        let lastH = window.innerHeight;
        this.addListener(window, "resize", () => {
            // Mobile address bars resize the height only: ignore small changes.
            if (window.innerWidth === lastW && Math.abs(window.innerHeight - lastH) < 150) {
                return;
            }
            lastW = window.innerWidth;
            lastH = window.innerHeight;
            clearTimeout(this.resizeTimer);
            this.resizeTimer = setTimeout(() => this.onResize(), 120);
        });
        this.addListener(this.viewport, "scroll", () => {
            if (this.pinned) {
                return;
            }
            const max = this.viewport.scrollWidth - this.viewport.clientWidth;
            this.setProgress(max > 0 ? clamp(this.viewport.scrollLeft / max) : 0);
        }, { passive: true });
    }

    onResize() {
        this.setupLayout();
        this.update();
    }

    setupLayout() {
        this.pinned = !prefersReducedMotion() && window.innerHeight >= 560;
        this.el.classList.toggle("tn-is-pinned", this.pinned);
        this.track.style.transform = "";
        if (this.pinned) {
            this.distance = Math.max(0, this.track.scrollWidth - this.viewport.clientWidth);
            // Important: below 768px the builder sets `section { height: auto !important }`.
            this.el.style.setProperty("height", `${this.distance + window.innerHeight}px`, "important");
            this.boxes = this.images.map((img) => {
                const rect = img.parentElement.getBoundingClientRect();
                return { img, left: rect.left, width: rect.width };
            });
        } else {
            this.el.style.height = "";
            for (const img of this.images) {
                img.style.removeProperty("--px");
            }
        }
        this.update();
    }

    update() {
        if (!this.pinned) {
            return;
        }
        const top = this.el.getBoundingClientRect().top;
        const progress = clamp(-top / (this.el.offsetHeight - window.innerHeight || 1));
        const shift = progress * this.distance;
        this.track.style.transform = `translate3d(${(-shift).toFixed(2)}px, 0, 0)`;
        this.setProgress(progress);
        const vw = window.innerWidth;
        for (const { img, left, width } of this.boxes) {
            const x = left - shift;
            if (x + width < -100 || x > vw + 100) {
                continue;
            }
            const offset = (x + width / 2 - vw / 2) / vw;
            img.style.setProperty("--px", `${(-offset * 8).toFixed(2)}%`);
        }
    }

    setProgress(p) {
        if (this.bar) {
            this.bar.style.transform = `scaleX(${p.toFixed(4)})`;
        }
        const label = pad(1 + Math.round(p * 3));
        if (this.count && label !== this.shown) {
            this.count.textContent = label;
            this.shown = label;
        }
    }

    reset() {
        clearTimeout(this.resizeTimer);
        this.el.classList.remove("tn-is-pinned");
        this.el.style.height = "";
        this.track.style.transform = "";
        for (const img of this.images) {
            img.style.removeProperty("--px");
        }
    }
}

/**
 * How it works: the sticky cards shrink as the next one covers them, and the
 * side index follows the card on top.
 */
export class TidyNestStack extends Interaction {
    static selector = ".s_tidynest_steps_stack";

    start() {
        this.cards = [...this.el.querySelectorAll(".tn-stack-card")];
        this.index = [...this.el.querySelectorAll(".tn-how-index li")];
        if (!this.cards.length) {
            return;
        }
        this.registerCleanup(() => {
            for (const card of this.cards) {
                card.style.transform = "";
            }
        });
        this.addListener(window, "scroll", this.update, { passive: true });
        this.update();
    }

    update() {
        let active = 0;
        const reduced = prefersReducedMotion();
        this.cards.forEach((card, i) => {
            const rect = card.getBoundingClientRect();
            const stickyTop = parseFloat(getComputedStyle(card).top) || 0;
            if (rect.top <= stickyTop + 4) {
                active = i;
            }
            const next = this.cards[i + 1];
            if (!next || reduced) {
                return;
            }
            const overlap = clamp((rect.bottom - next.getBoundingClientRect().top) / rect.height);
            card.style.transform = `scale(${1 - overlap * 0.06})`;
        });
        this.index.forEach((li, i) => li.classList.toggle("tn-is-active", i === active));
    }
}

/**
 * Before and after: a draggable comparison with room tabs.
 */
export class TidyNestBeforeAfter extends Interaction {
    static selector = ".s_tidynest_before_after";

    start() {
        this.slider = this.el.querySelector(".tn-ba-slider");
        this.range = this.el.querySelector(".tn-ba-range");
        this.before = this.el.querySelector(".tn-ba-before");
        this.after = this.el.querySelector(".tn-ba-after");
        this.tabs = [...this.el.querySelectorAll(".tn-ba-tab")];
        if (!this.slider || !this.range) {
            return;
        }
        this.registerCleanup(() => this.slider.style.setProperty("--pos", "50%"));
        this.addListener(this.range, "input", () => this.setPos(this.range.value));
        this.addListener(this.range, "pointerdown", () => this.slider.classList.add("tn-is-dragging"));
        for (const ev of ["pointerup", "pointercancel", "blur"]) {
            this.addListener(this.range, ev, () => this.slider.classList.remove("tn-is-dragging"));
        }
        for (const tab of this.tabs) {
            this.addListener(tab, "click", () => this.selectTab(tab));
        }
        if ("IntersectionObserver" in window && !prefersReducedMotion()) {
            this.io = new IntersectionObserver((entries) => {
                if (entries[0].isIntersecting) {
                    this.io.disconnect();
                    this.sweep();
                }
            }, { threshold: 0.5 });
            this.io.observe(this.slider);
            this.registerCleanup(() => this.io.disconnect());
        }
    }

    setPos(v) {
        this.slider.style.setProperty("--pos", `${v}%`);
    }

    sweep() {
        const t0 = performance.now();
        const frame = (now) => {
            const t = clamp((now - t0) / 2000);
            const v = 50 + Math.sin(t * Math.PI * 2) * 24 * (1 - t);
            this.setPos(v);
            this.range.value = v;
            if (t < 1) {
                this.frame = requestAnimationFrame(frame);
            }
        };
        frame(t0);
        this.registerCleanup(() => cancelAnimationFrame(this.frame));
    }

    selectTab(tab) {
        if (tab.classList.contains("tn-is-active")) {
            return;
        }
        for (const t of this.tabs) {
            t.classList.remove("tn-is-active");
            t.setAttribute("aria-selected", "false");
        }
        tab.classList.add("tn-is-active");
        tab.setAttribute("aria-selected", "true");
        const { img: src, label } = tab.dataset;
        this.slider.classList.add("tn-is-switching");
        const pre = new Image();
        pre.onload = pre.onerror = () => setTimeout(() => {
            this.after.src = this.before.src = src;
            this.after.alt = `${label} after cleaning`;
            this.before.alt = `${label} before cleaning`;
            this.setPos(50);
            this.range.value = 50;
            this.slider.classList.remove("tn-is-switching");
        }, 250);
        pre.src = src;
    }
}

/**
 * Reviews: an editorial quote rotator. The quotes of the website testimonials
 * replace the sample quotes of the snippet once they are loaded.
 */
export class TidyNestReviews extends Interaction {
    static selector = ".s_tidynest_reviews";
    static DURATION = 7000;

    setup() {
        this.stage = this.el.querySelector("[data-tn-reviews]");
        this.count = this.el.querySelector(".tn-rev-count");
        this.current = this.el.querySelector(".tn-rev-count b");
        this.buttons = this.el.querySelectorAll(".tn-reviews-nav .tn-round-btn");
        this.progress = this.el.querySelector(".tn-rev-progress span");
        this.index = 0;
        this.saved = null;
    }

    async willStart() {
        if (!this.stage) {
            return;
        }
        const html = await this.waitFor(rpc("/tidynest/reviews", {}));
        if (html) {
            this.saved = [...this.stage.childNodes];
            const holder = document.createElement("div");
            setElementContent(holder, markup(html));
            this.stage.replaceChildren(...holder.childNodes);
        }
    }

    start() {
        this.quotes = this.stage ? [...this.stage.querySelectorAll(".tn-quote")] : [];
        if (!this.quotes.length) {
            return;
        }
        this.registerCleanup(() => {
            clearTimeout(this.timer);
            if (this.saved) {
                this.stage.replaceChildren(...this.saved);
            }
        });
        if (this.count?.lastChild) {
            this.countText = this.count.lastChild.textContent;
            this.count.lastChild.textContent = ` / ${pad(this.quotes.length)}`;
            this.registerCleanup(() => (this.count.lastChild.textContent = this.countText));
        }
        this.addListener(this.buttons[0], "click", () => this.show(this.index - 1));
        this.addListener(this.buttons[1], "click", () => this.show(this.index + 1));
        this.addListener(this.stage, "mouseenter", () => this.stopAuto());
        this.addListener(this.stage, "mouseleave", () => this.startAuto());
        let startX = null;
        this.addListener(this.stage, "pointerdown", (ev) => (startX = ev.clientX));
        this.addListener(this.stage, "pointerup", (ev) => {
            if (startX === null) {
                return;
            }
            const dx = ev.clientX - startX;
            if (Math.abs(dx) > 50) {
                this.show(this.index + (dx < 0 ? 1 : -1));
            }
            startX = null;
        });
        this.show(0);
    }

    show(i) {
        this.index = (i + this.quotes.length) % this.quotes.length;
        this.quotes.forEach((quote, n) => {
            quote.classList.toggle("tn-is-active", n === this.index);
            quote.setAttribute("aria-hidden", String(n !== this.index));
        });
        if (this.current) {
            this.current.textContent = pad(this.index + 1);
        }
        this.startAuto();
    }

    startAuto() {
        clearTimeout(this.timer);
        this.progress?.classList.remove("tn-is-running");
        if (prefersReducedMotion() || this.quotes.length < 2) {
            return;
        }
        if (this.progress) {
            void this.progress.offsetWidth;
            this.progress.style.setProperty("--dur", `${TidyNestReviews.DURATION}ms`);
            this.progress.classList.add("tn-is-running");
        }
        this.timer = setTimeout(() => this.show(this.index + 1), TidyNestReviews.DURATION);
    }

    stopAuto() {
        clearTimeout(this.timer);
        this.progress?.classList.remove("tn-is-running");
    }
}

/**
 * FAQ: smooth open and close, one answer open at a time.
 */
export class TidyNestFaq extends Interaction {
    static selector = ".s_tidynest_faq";
    static EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

    start() {
        this.items = [...this.el.querySelectorAll("details.tn-faq")];
        for (const item of this.items) {
            this.addListener(item.querySelector("summary"), "click", (ev) => {
                ev.preventDefault();
                const opening = !item.open || item.classList.contains("tn-is-closing");
                if (opening) {
                    for (const other of this.items) {
                        if (other !== item && other.open && !other.classList.contains("tn-is-closing")) {
                            this.animate(other, false);
                        }
                    }
                }
                this.animate(item, opening);
            });
        }
        this.registerCleanup(() => {
            for (const item of this.items) {
                item._faqAnim?.cancel();
                clearTimeout(item._faqTimer);
                item.classList.remove("tn-is-closing");
            }
        });
    }

    animate(item, open) {
        const body = item.querySelector(".tn-faq-body");
        if (!body || prefersReducedMotion()) {
            item.open = open;
            item.classList.remove("tn-is-closing");
            return;
        }
        item._faqAnim?.cancel();
        clearTimeout(item._faqTimer);
        const ease = TidyNestFaq.EASE;
        if (open) {
            item.classList.remove("tn-is-closing");
            item.open = true;
            const h = body.scrollHeight;
            item._faqAnim = body.animate(
                [{ height: "0px", opacity: 0 }, { height: `${h}px`, opacity: 1 }],
                { duration: 480, easing: ease });
            item._faqAnim.onfinish = () => (item._faqAnim = null);
        } else {
            const h = body.offsetHeight;
            item.classList.add("tn-is-closing");
            item._faqAnim = body.animate(
                [{ height: `${h}px`, opacity: 1 }, { height: "0px", opacity: 0 }],
                { duration: 420, easing: ease });
            const finish = () => {
                if (!item.classList.contains("tn-is-closing")) {
                    return;
                }
                item.open = false;
                item.classList.remove("tn-is-closing");
                item._faqAnim = null;
            };
            item._faqAnim.onfinish = finish;
            item._faqTimer = setTimeout(finish, 480);
        }
    }
}

/**
 * Contact form: message counter and the valid tick of the fields. The
 * submission and the validation are those of the website form.
 */
export class TidyNestContactForm extends Interaction {
    static selector = ".tn-cf";

    start() {
        const message = this.el.querySelector("textarea");
        const counter = this.el.querySelector(".tn-cf-count");
        if (message && counter) {
            const max = parseInt(message.getAttribute("maxlength")) || 600;
            const update = () => {
                counter.textContent = `${message.value.length} / ${max}`;
                counter.classList.toggle("tn-is-near", message.value.length > max * 0.9);
            };
            this.addListener(message, "input", update);
            update();
        }
        for (const input of this.el.querySelectorAll(".tn-cf-input input")) {
            const field = input.closest(".tn-field");
            const check = () => field.classList.toggle("tn-is-valid", !!input.value && input.checkValidity());
            this.addListener(input, "input", check);
            this.addListener(input, "blur", check);
            check();
        }
        this.registerCleanup(() => {
            for (const field of this.el.querySelectorAll(".tn-field.tn-is-valid")) {
                field.classList.remove("tn-is-valid");
            }
        });
    }
}

registry
    .category("public.interactions")
    .add("theme_tidynest.hero", TidyNestHero)
    .add("theme_tidynest.services", TidyNestServices)
    .add("theme_tidynest.stack", TidyNestStack)
    .add("theme_tidynest.before_after", TidyNestBeforeAfter)
    .add("theme_tidynest.reviews", TidyNestReviews)
    .add("theme_tidynest.faq", TidyNestFaq)
    .add("theme_tidynest.contact_form", TidyNestContactForm);
