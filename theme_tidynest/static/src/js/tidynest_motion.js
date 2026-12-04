/**
 * TidyNest motion layer.
 *
 * Smooth scrolling (Lenis), scroll reveals, count-up figures, the hero intro,
 * the floating back-to-top button with its progress ring and the hide of that
 * button while the footer is on screen. Every change made to the page is
 * undone when the interaction stops (edit mode), so no animation state is
 * ever saved in the page.
 */
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

const clamp = (v, min = 0, max = 1) => Math.min(Math.max(v, min), max);
const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const RING_LENGTH = 150.8;

export class TidyNestMotion extends Interaction {
    static selector = ".tn-wrap";

    setup() {
        this.doc = this.el.ownerDocument;
        this.html = this.doc.documentElement;
        this.reduced = prefersReducedMotion();
        this.lenis = null;
        this.observers = [];
    }

    start() {
        this.registerCleanup(() => this.revert());
        this.html.classList.add("tn-js");
        this.setupLenis();
        this.setupReveals();
        this.setupCounts();
        this.setupBackToTop();
        this.setupFooterWatch();
        // Hero title lines slide up once the page is painted.
        requestAnimationFrame(() => requestAnimationFrame(() => this.el.classList.add("tn-is-loaded")));
        // The header height drives the offset of the hero and of the pinned gallery.
        this.syncHeaderHeight();
        this.addListener(window, "resize", this.syncHeaderHeight);
    }

    // ---------------------------------------------------------------------
    // Smooth scroll
    // ---------------------------------------------------------------------

    setupLenis() {
        const { Lenis } = window;
        if (!Lenis || this.reduced) {
            return;
        }
        const lenis = new Lenis({
            lerp: 0.085, smoothWheel: true, wheelMultiplier: 1,
            prevent: (node) => !!node.closest?.(".offcanvas.show, .modal.show"),
        });
        this.lenis = lenis;
        const raf = (time) => {
            lenis.raf(time);
            this.lenisFrame = requestAnimationFrame(raf);
        };
        this.lenisFrame = requestAnimationFrame(raf);
        this.bodyObserver = new MutationObserver(() => {
            const locked = this.doc.body.classList.contains("tn-no-scroll")
                || this.doc.body.classList.contains("modal-open");
            if (locked) {
                lenis.stop();
            } else {
                lenis.start();
            }
        });
        this.bodyObserver.observe(this.doc.body, { attributes: true, attributeFilter: ["class"] });
        // Smooth in-page anchors.
        this.addListener(this.el, "click", (ev) => {
            const link = ev.target.closest('a[href*="#"]');
            if (!link || ev.defaultPrevented) {
                return;
            }
            const [path, hash] = link.getAttribute("href").split("#");
            if (!hash || (path && path !== window.location.pathname)) {
                return;
            }
            const target = this.el.querySelector(`[id="${CSS.escape(hash)}"]`);
            if (!target) {
                return;
            }
            ev.preventDefault();
            lenis.scrollTo(target, { duration: 1.4, offset: -20 });
        });
        window.tidynestScroll = { lenis, to: (y) => lenis.scrollTo(y, { duration: 1.4 }) };
        this.registerCleanup(() => delete window.tidynestScroll);
    }

    scrollTo(y) {
        if (this.lenis) {
            this.lenis.scrollTo(y, { duration: 1.4 });
        } else {
            window.scrollTo({ top: y, behavior: this.reduced ? "auto" : "smooth" });
        }
    }

    // ---------------------------------------------------------------------
    // Reveals and counters
    // ---------------------------------------------------------------------

    setupReveals() {
        const items = this.el.querySelectorAll(".tn-reveal");
        if (!("IntersectionObserver" in window) || this.reduced) {
            for (const el of items) {
                el.classList.add("tn-is-visible");
            }
            return;
        }
        const io = new IntersectionObserver((entries) => {
            for (const entry of entries) {
                if (entry.isIntersecting) {
                    entry.target.classList.add("tn-is-visible");
                    io.unobserve(entry.target);
                }
            }
        }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
        for (const el of items) {
            io.observe(el);
        }
        this.observers.push(io);
    }

    setupCounts() {
        if (!("IntersectionObserver" in window) || this.reduced) {
            return;
        }
        const io = new IntersectionObserver((entries) => {
            for (const entry of entries) {
                if (entry.isIntersecting) {
                    this.countUp(entry.target);
                    io.unobserve(entry.target);
                }
            }
        }, { threshold: 0.6 });
        for (const el of this.el.querySelectorAll("[data-count]")) {
            io.observe(el);
        }
        this.observers.push(io);
    }

    countUp(el) {
        const end = parseInt(el.dataset.count, 10);
        const suffix = el.dataset.suffix || "";
        const format = new Intl.NumberFormat("en-US");
        const start = performance.now();
        const frame = (now) => {
            const p = clamp((now - start) / 1800);
            el.textContent = format.format(Math.round(end * (1 - Math.pow(1 - p, 4)))) + suffix;
            if (p < 1) {
                this.countFrame = requestAnimationFrame(frame);
            }
        };
        frame(start);
    }

    // ---------------------------------------------------------------------
    // Back to top, footer
    // ---------------------------------------------------------------------

    setupBackToTop() {
        this.backToTop = this.el.querySelector(".tn-back-to-top");
        this.ring = this.el.querySelector(".tn-btt-ring circle");
        const update = () => {
            const y = window.scrollY;
            const max = this.doc.documentElement.scrollHeight - window.innerHeight;
            this.backToTop?.classList.toggle("tn-is-visible", y > window.innerHeight);
            if (this.ring && max > 0) {
                this.ring.style.strokeDashoffset = RING_LENGTH * (1 - clamp(y / max));
            }
        };
        this.addListener(window, "scroll", update, { passive: true });
        update();
        const toTop = () => this.scrollTo(0);
        this.addListener(this.backToTop, "click", toTop);
        const footerTop = this.el.querySelector(".tn-footer-top");
        if (footerTop) {
            this.addListener(footerTop, "click", toTop);
        }
    }

    setupFooterWatch() {
        const shell = this.el.querySelector(".tn-footer-shell");
        if (!shell || !("IntersectionObserver" in window)) {
            return;
        }
        const io = new IntersectionObserver(([entry]) => {
            this.doc.body.classList.toggle("tn-footer-in-view", entry.isIntersecting);
        }, { threshold: 0.15 });
        io.observe(shell);
        this.observers.push(io);
    }

    syncHeaderHeight() {
        const header = this.doc.querySelector("header#top");
        if (header) {
            this.html.style.setProperty("--header-h", `${header.offsetHeight}px`);
        }
    }

    // ---------------------------------------------------------------------
    // Cleanup
    // ---------------------------------------------------------------------

    revert() {
        for (const io of this.observers) {
            io.disconnect();
        }
        this.bodyObserver?.disconnect();
        cancelAnimationFrame(this.lenisFrame);
        cancelAnimationFrame(this.countFrame);
        this.lenis?.destroy();
        this.html.classList.remove("tn-js");
        this.html.style.removeProperty("--header-h");
        this.el.classList.remove("tn-is-loaded");
        this.doc.body.classList.remove("tn-footer-in-view");
        for (const el of this.el.querySelectorAll(".tn-reveal.tn-is-visible")) {
            el.classList.remove("tn-is-visible");
        }
    }
}

registry.category("public.interactions").add("theme_tidynest.motion", TidyNestMotion);
