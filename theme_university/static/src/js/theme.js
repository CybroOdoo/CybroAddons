
/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

// ============================================================
// 1. Scroll-reveal animation
// ============================================================
export class ThemeUniversityScrollReveal extends Interaction {
    static selector = ".reveal";

    start() {
        if (window.top !== window.self) {
            this.el.classList.add("revealed");
            return;
        }

        if (typeof IntersectionObserver === "undefined") {
            this.el.classList.add("revealed");
            return;
        }

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        this.waitForTimeout(() => {
                            entry.target.classList.add("revealed");
                        }, 80);
                        observer.unobserve(entry.target);
                    }
                });
            },
            {
                threshold: 0.12,
                rootMargin: "0px 0px -40px 0px",
            }
        );

        observer.observe(this.el);
        this.registerCleanup(() => observer.disconnect());
    }
}

// ============================================================
// 2. Fixed header and topbar visibility offset
// ============================================================
export class ThemeUniversityHeaderOffset extends Interaction {
    static selector = ".site-header";

    setup() {
        this.topbar = this.el.querySelector(".topbar");
        this.navMenu = this.el.querySelector("#navMenu");
    }

    start() {
        this.updateHeaderOffset = () => {
            if (this.topbar) {
                this.el.style.setProperty(
                    "--topbar-height",
                    `${this.topbar.offsetHeight}px`
                );
            }

            document.body.style.paddingTop = `${this.el.offsetHeight}px`;
        };

        this.updateTopbarVisibility = () => {
            this.el.classList.toggle("topbar-hidden", window.scrollY > 80);
            this.updateHeaderOffset();
        };

        this.updateHeaderOffset();
        this.updateTopbarVisibility();

        this.addListener(window, "scroll", this.updateTopbarVisibility, {
            passive: true,
        });
        this.addListener(window, "resize", this.updateHeaderOffset, {
            passive: true,
        });

        if (this.navMenu) {
            this.addListener(
                this.navMenu,
                "shown.bs.collapse",
                this.updateHeaderOffset
            );
            this.addListener(
                this.navMenu,
                "hidden.bs.collapse",
                this.updateHeaderOffset
            );
        }

        // Active navigation state
        const currentPage =
            window.location.pathname.split("/").pop() || "index.html";

        const academicsPages = [
            "academics",
            "undergraduate",
            "graduate",
            "online-learning",
            "research-centers",
        ];

        const campusLifePages = [
            "campus-life",
            "housing-dining",
            "clubs-orgs",
            "athletics",
            "health-wellness",
        ];

        const currentLink = [
            ...this.el.querySelectorAll("[data-nav-page]"),
        ].find((link) => link.dataset.navPage === currentPage);

        if (currentLink) {
            currentLink.classList.add("active");
        } else {
            const pathParts = window.location.pathname.split("/");
            const firstPart = pathParts[1] || "";
            const secondPart = pathParts[2] || "";

            if (
                academicsPages.includes(firstPart) ||
                academicsPages.includes(secondPart)
            ) {
                this.el
                    .querySelector('[data-nav-section="academics"]')
                    ?.classList.add("active");
            } else if (
                campusLifePages.includes(firstPart) ||
                campusLifePages.includes(secondPart)
            ) {
                this.el
                    .querySelector('[data-nav-section="campus-life"]')
                    ?.classList.add("active");
            }
        }
    }

    destroy() {
        // Remove the header's inline offset when this interaction is destroyed.
        // Only reset it if the body still has the value this header assigned.
        const expectedPadding = `${this.el.offsetHeight}px`;
        if (document.body.style.paddingTop === expectedPadding) {
            document.body.style.paddingTop = "";
        }
    }
}

// ============================================================
// 3. Navbar shrink and shadow on scroll
// ============================================================
export class ThemeUniversityNavbarScroll extends Interaction {
    static selector = "#mainNavbar";

    start() {
        this.onScroll = () => {
            this.el.classList.toggle("scrolled", window.scrollY > 60);
        };

        this.addListener(window, "scroll", this.onScroll, {
            passive: true,
        });

        this.onScroll();
    }
}

// ============================================================
// 4. Back-to-top button
// ============================================================
export class ThemeUniversityBackToTop extends Interaction {
    static selector = "#backToTop";

    start() {
        this.onScroll = () => {
            this.el.classList.toggle("visible", window.scrollY > 500);
        };

        this.addListener(window, "scroll", this.onScroll, {
            passive: true,
        });

        this.onScroll();
    }

    onClick(ev) {
        ev.preventDefault();
        window.scrollTo({
            top: 0,
            behavior: "smooth",
        });
    }

    dynamicContent = {
        _root: {
            "t-on-click": this.onClick,
        },
    };
}

// ============================================================
// 5. Program filter tabs
// ============================================================
export class ThemeUniversityProgramFilter extends Interaction {
    static selector = "#programFilterTabs";

    setup() {
        this.grid = document.getElementById("programGrid");
        this.countEl = document.getElementById("programCount");
        this.emptyEl = document.getElementById("programEmpty");
    }

    start() {
        this.addListener(this.el, "click", (ev) => {
            const btn = ev.target.closest(".nav-link");

            if (!btn || !this.el.contains(btn)) {
                return;
            }

            ev.preventDefault();

            this.el.querySelectorAll(".nav-link").forEach((tab) => {
                tab.classList.remove("active");
            });
            btn.classList.add("active");

            if (!this.grid) {
                return;
            }

            const filter = btn.dataset.filter;
            const items = [
                ...this.grid.querySelectorAll(".program-item"),
            ];

            items.forEach((item) => {
                const show =
                    filter === "all" || item.dataset.category === filter;

                if (!show) {
                    item.classList.add("hiding");
                }
            });

            this.waitForTimeout(() => {
                let visible = 0;

                items.forEach((item) => {
                    const show =
                        filter === "all" ||
                        item.dataset.category === filter;

                    if (show) {
                        item.classList.remove("hiding", "hidden");
                        visible++;
                    } else {
                        item.classList.add("hidden");
                        item.classList.remove("hiding");
                    }
                });

                if (this.countEl) {
                    this.countEl.textContent = String(visible);
                }

                if (this.emptyEl) {
                    this.emptyEl.classList.toggle("d-none", visible > 0);
                }
            }, 320);
        });
    }
}

// ============================================================
// 6. Statistics counter animation
// ============================================================
export class ThemeUniversityCounters extends Interaction {
    static selector = ".stat-num";

    start() {
        if (typeof IntersectionObserver === "undefined") {
            this.animate();
            return;
        }

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        this.animate();
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.5 }
        );

        observer.observe(this.el);
        this.registerCleanup(() => observer.disconnect());
    }

    animate() {
        const hasDataTarget = this.el.dataset.target !== undefined;
        const raw = hasDataTarget
            ? this.el.dataset.target
            : this.el.textContent.trim();

        const target = parseInt(String(raw).replace(/[^0-9]/g, ""), 10);

        if (!Number.isFinite(target)) {
            return;
        }

        const suffix = hasDataTarget
            ? ""
            : String(raw).replace(/[0-9,]/g, "");

        const duration = 1600;
        const start = performance.now();

        const step = (now) => {
            if (this.isDestroyed) {
                return;
            }

            const progress = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = Math.floor(eased * target);

            this.el.textContent =
                current.toLocaleString() + suffix;

            if (progress < 1) {
                requestAnimationFrame(step);
            }
        };

        requestAnimationFrame(step);
    }
}

// ============================================================
// 7. Smooth scrolling for hash links
// ============================================================
export class ThemeUniversitySmoothScroll extends Interaction {
    static selector = "a[href^='#']";

    start() {
        this.addListener(this.el, "click", (ev) => {
            const href = this.el.getAttribute("href");

            if (!href || href === "#") {
                return;
            }

            let target;
            try {
                target = document.querySelector(href);
            } catch {
                // Ignore malformed CSS selectors in href.
                return;
            }

            if (target) {
                ev.preventDefault();
                target.scrollIntoView({
                    behavior: "smooth",
                    block: "start",
                });
            }
        });
    }
}

// ============================================================
// Register all interactions
// ============================================================
const interactions = registry.category("public.interactions");

interactions.add(
    "theme_university.scroll_reveal",
    ThemeUniversityScrollReveal
);
interactions.add(
    "theme_university.header_offset",
    ThemeUniversityHeaderOffset
);
interactions.add(
    "theme_university.navbar_scroll",
    ThemeUniversityNavbarScroll
);
interactions.add(
    "theme_university.back_to_top",
    ThemeUniversityBackToTop
);
interactions.add(
    "theme_university.program_filter",
    ThemeUniversityProgramFilter
);
interactions.add(
    "theme_university.counters",
    ThemeUniversityCounters
);
interactions.add(
    "theme_university.smooth_scroll",
    ThemeUniversitySmoothScroll
);
