import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class GreenscapeTheme extends Interaction {
    static selector = ".greenscape-home, .greenscape-contact";

    /**
     * Initialize all interactive Greenscape website behaviors.
     */
    start() {
        this._initStickyNavbar();
        this._initMobileMenu();
        this._initActiveNavLink();
        this._initPortfolioFilter();
        this._initSmoothScroll();
    }

    /**
     * Toggle the navbar scrolled state when the page moves past the hero area.
     */
    _initStickyNavbar() {
        const navbar = this.el.querySelector(".navbar");
        if (!navbar) {
            return;
        }
        const handleScroll = () => {
            navbar.classList.toggle("scrolled", window.scrollY > 60);
        };
        this.addListener(window, "scroll", handleScroll, { passive: true });
        handleScroll();
    }

    /**
     * Bind mobile menu open, close, and accessibility state handlers.
     */
    _initMobileMenu() {
        const hamburger = this.el.querySelector(".hamburger");
        const navLinks = this.el.querySelector(".nav-links");
        if (hamburger && navLinks) {
            this.addListener(hamburger, "click", () => {
                const isOpen = navLinks.classList.toggle("open");
                hamburger.classList.toggle("open");
                hamburger.setAttribute("aria-expanded", isOpen ? "true" : "false");
            });
            navLinks.querySelectorAll("a").forEach((link) => {
                this.addListener(link, "click", () => {
                    navLinks.classList.remove("open");
                    hamburger.classList.remove("open");
                    hamburger.setAttribute("aria-expanded", "false");
                });
            });
        }
    }

    /**
     * Mark the navigation link that matches the current page URL as active.
     */
    _initActiveNavLink() {
        const currentPage = window.location.pathname;
        this.el.querySelectorAll(".nav-links a").forEach((link) => {
            const href = (link.getAttribute("href") || "").split("#")[0];
            if (href === currentPage || (currentPage === "/" && href === "/")) {
                link.classList.add("active");
            } else if (currentPage !== "/" && href !== "/") {
                link.classList.remove("active");
            }
        });
    }

    /**
     * Filter portfolio cards by the selected project category.
     */
    _initPortfolioFilter() {
        const filterBtns = this.el.querySelectorAll(".filter-btn");
        const portfolioItems = this.el.querySelectorAll(".portfolio-item");
        if (filterBtns.length > 0 && portfolioItems.length > 0) {
            filterBtns.forEach((btn) => {
                this.addListener(btn, "click", () => {
                    filterBtns.forEach((b) => b.classList.remove("active"));
                    btn.classList.add("active");
                    const filter = btn.dataset.filter;
                    portfolioItems.forEach((item) => {
                        item.classList.toggle(
                            "hidden",
                            filter !== "all" && item.dataset.category !== filter
                        );
                    });
                });
            });
        }
    }

    /**
     * Smoothly scroll to in-page anchor targets while accounting for the navbar.
     */
    _initSmoothScroll() {
        this.el.querySelectorAll('a[href^="#"]').forEach((anchor) => {
            this.addListener(anchor, "click", (e) => {
                const href = anchor.getAttribute("href");
                if (href && href !== "#" && href.startsWith("#")) {
                    const target = document.querySelector(href);
                    if (target) {
                        e.preventDefault();
                        window.scrollTo({ top: target.offsetTop - 80, behavior: "smooth" });
                    }
                }
            });
        });
    }

    /**
     * Display a temporary toast notification.
     *
     * @param {string} msg Notification message to show.
     * @param {string} [type='success'] Notification style type.
     */
    _showNotification(msg, type = "success") {
        const toast = document.createElement("div");
        toast.innerHTML = `<span>${type === "success" ? "&#10003;" : "!"}</span> ${msg}`;
        toast.style.cssText = `
          position:fixed; bottom:28px; right:28px; z-index:9999;
          background:${type === "success" ? "var(--primary)" : "#e53935"};
          color:white; padding:16px 24px; border-radius:12px;
          box-shadow:0 8px 24px rgba(0,0,0,0.2); font-size:0.9rem;
          display:flex; align-items:center; gap:10px;
          max-width:380px; font-family:var(--font-primary);
        `;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 4000);
    }
}

registry
    .category("public.interactions")
    .add("theme_greenscape_landscaping.greenscape_theme", GreenscapeTheme);
