
/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class SolarionTheme extends Interaction {
    static selector = "#wrapwrap";

    setup() {
        this.nav = this.el.querySelector(".nav");
        this.toggle = this.el.querySelector("#navToggle");
        this.drawer = this.el.querySelector("#navDrawer");

        this.revealObserver = null;
        this.counterObserver = null;
        this.animationFrames = new Set();
    }

    start() {
        this._initNav();
        this._initReveal();
        this._initCounters();
        this._initTechSteps();
        this._initFaq();
    }

    // ---------------------------------------------------------
    // 1. Navbar and mobile navigation
    // ---------------------------------------------------------

    _initNav() {
        if (this.nav) {
            this.onScroll = () => {
                this.nav.classList.toggle(
                    "nav--scrolled",
                    window.scrollY > 20
                );
            };

            this.addListener(window, "scroll", this.onScroll, {
                passive: true,
            });

            this.onScroll();
        }

        if (!this.toggle || !this.drawer) {
            return;
        }

        this.toggleDrawer = (show) => {
            const isOpen =
                typeof show === "boolean"
                    ? show
                    : !this.drawer.classList.contains("open");

            this.drawer.classList.toggle("open", isOpen);
            this.toggle.classList.toggle("open", isOpen);

            document.body.classList.toggle("nav-open", isOpen);
            document.documentElement.classList.toggle(
                "nav-open",
                isOpen
            );
        };

        this.addListener(this.toggle, "click", (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            this.toggleDrawer();
        });

        this.addListener(this.drawer, "click", (ev) => {
            const link = ev.target.closest(".nav__links a");

            if (link && window.innerWidth <= 768) {
                this.toggleDrawer(false);
            }
        });
    }

    // ---------------------------------------------------------
    // 2. Scroll reveal animation
    // ---------------------------------------------------------

    _initReveal() {
        const revealElements = this.el.querySelectorAll(
            '[data-reveal="true"], .service-card, .stat-card, ' +
            '.testimonial-card, .pillar, .contact__info-card'
        );

        if (!revealElements.length) {
            return;
        }

        if (typeof IntersectionObserver === "undefined") {
            revealElements.forEach((el) => {
                el.classList.add("is-revealed", "revealed");
            });
            return;
        }

        this.revealObserver = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add(
                            "is-revealed",
                            "revealed"
                        );

                        this.revealObserver.unobserve(entry.target);
                    }
                });
            },
            {
                threshold: 0.1,
                rootMargin: "0px 0px -50px 0px",
            }
        );

        revealElements.forEach((el) => {
            this.revealObserver.observe(el);
        });

        this.registerCleanup(() => {
            this.revealObserver?.disconnect();
        });
    }

    // ---------------------------------------------------------
    // 3. Counter animation
    // ---------------------------------------------------------

    _initCounters() {
        const counters = this.el.querySelectorAll("[data-count]");

        if (!counters.length) {
            return;
        }

        if (typeof IntersectionObserver === "undefined") {
            counters.forEach((el) => this._animateCounter(el));
            return;
        }

        this.counterObserver = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        this._animateCounter(entry.target);

                        this.counterObserver.unobserve(entry.target);
                    }
                });
            },
            {
                threshold: 0.5,
            }
        );

        counters.forEach((el) => {
            this.counterObserver.observe(el);
        });

        this.registerCleanup(() => {
            this.counterObserver?.disconnect();
        });
    }

    _animateCounter(el) {
        const target = parseInt(el.getAttribute("data-count"), 10);

        if (!Number.isFinite(target)) {
            return;
        }

        let start = 0;
        const duration = 2000;
        const step = target / (duration / 16);

        const animate = () => {
            if (this.isDestroyed) {
                return;
            }

            start += step;

            if (start < target) {
                el.innerText = Math.floor(start).toLocaleString();

                const frame = requestAnimationFrame(() => {
                    this.animationFrames.delete(frame);
                    animate();
                });

                this.animationFrames.add(frame);
            } else {
                el.innerText = target.toLocaleString();
            }
        };

        animate();
    }

    // ---------------------------------------------------------
    // 4. Technology steps
    // ---------------------------------------------------------

    _initTechSteps() {
        const steps = this.el.querySelectorAll(".tech__step");

        if (!steps.length) {
            return;
        }

        steps.forEach((step) => {
            this.addListener(step, "click", () => {
                steps.forEach((item) => {
                    item.classList.remove("active");
                });

                step.classList.add("active");
            });
        });
    }

    // ---------------------------------------------------------
    // 5. FAQ accordion
    // ---------------------------------------------------------

    _initFaq() {
        const faqItems = this.el.querySelectorAll(".faq-item");

        if (!faqItems.length) {
            return;
        }

        faqItems.forEach((item) => {
            const question = item.querySelector(".faq-item__q");

            if (!question) {
                return;
            }

            this.addListener(question, "click", () => {
                const isOpen = item.classList.contains("open");

                faqItems.forEach((faq) => {
                    faq.classList.remove("open");
                });

                if (!isOpen) {
                    item.classList.add("open");
                }
            });
        });
    }

    // ---------------------------------------------------------
    // Cleanup
    // ---------------------------------------------------------

    destroy() {
        this.animationFrames.forEach((frame) => {
            cancelAnimationFrame(frame);
        });

        this.animationFrames.clear();

        if (this.drawer && this.toggle) {
            this.drawer.classList.remove("open");
            this.toggle.classList.remove("open");

            document.body.classList.remove("nav-open");
            document.documentElement.classList.remove("nav-open");
        }
    }
}

// Register Solarion theme interaction

registry.category("public.interactions").add(
    "theme_solarion.solarion_theme",
    SolarionTheme
);
