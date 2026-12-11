import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/**
 * Theme Modern Portfolio - Layout Interactions
 * Handles header shadow, mobile menu, dropdowns, and animations
 */
export class ModernPortfolioLayout extends Interaction {
    static selector = "#wrapwrap";

    start() {
        this.headerEl = this.el.querySelector("header#top");
        this.setupHeader();
        this.setupDropdowns();
        this.setupGradientText();
        this.setupStatsCounter();
    }

    setupHeader() {
        const headerEl = this.headerEl;
        if (!headerEl) {
            return;
        }
        // Header shadow on scroll
        this.addListener(window, "scroll", () => {
            headerEl.classList.toggle("header-shadow", window.scrollY > 10);
        });

        // Mobile menu toggle
        const menuToggle = this.el.querySelector(".menu-toggle");
        if (!menuToggle) {
            return;
        }
        this.addListener(menuToggle, "click", (ev) => {
            ev.stopPropagation();
            headerEl.classList.toggle("menu-open");
        });
        // Close menu when clicking nav links
        this.addListener(headerEl.querySelectorAll(".menucol a"), "click", () => {
            headerEl.classList.remove("menu-open");
        });
        // Close menu when clicking outside
        this.addListener(document, "click", (ev) => {
            if (!headerEl.contains(ev.target)) {
                headerEl.classList.remove("menu-open");
            }
        });
    }

    setupDropdowns() {
        const dropdownFields = this.el.querySelectorAll(".dropdown-field");
        if (!dropdownFields.length) {
            return;
        }
        for (const field of dropdownFields) {
            const header = field.querySelector(".dropdown-header");
            if (!header) {
                continue;
            }
            this.addListener(header, "click", (ev) => {
                ev.stopPropagation();
                field.classList.toggle("active");
                // Close other dropdowns
                for (const otherField of dropdownFields) {
                    if (otherField !== field) {
                        otherField.classList.remove("active");
                    }
                }
            });
            this.addListener(field.querySelectorAll(".dropdown-option"), "click", (ev) => {
                ev.stopPropagation();
                const span = header.querySelector("span:first-child");
                if (span) {
                    span.textContent = ev.currentTarget.textContent;
                }
                field.classList.remove("active");
            });
        }
        // Close dropdowns when clicking outside
        this.addListener(document, "click", () => {
            for (const field of dropdownFields) {
                field.classList.remove("active");
            }
        });
    }

    setupGradientText() {
        // Gradient text animation for .subpara
        const subpara = this.el.querySelector(".subpara");
        if (!subpara) {
            return;
        }
        const startColor = [200, 200, 200];
        const endColor = [0, 0, 0];
        const originalHtml = subpara.innerHTML;
        const words = subpara.textContent.trim().split(/\s+/);
        subpara.replaceChildren();
        words.forEach((word, index) => {
            const span = document.createElement("span");
            span.className = "word";
            span.style.color = "rgb(200,200,200)";
            span.textContent = word;
            subpara.append(span);
            if (index < words.length - 1) {
                subpara.append(" ");
            }
        });
        // Put the original text back when the interaction stops (e.g. edit mode)
        this.registerCleanup(() => {
            subpara.innerHTML = originalHtml;
        });

        const wordSpans = subpara.querySelectorAll(".word");
        this.addListener(window, "scroll", () => {
            const viewportHeight = window.innerHeight;
            const screenCenter = viewportHeight / 2;
            for (const span of wordSpans) {
                const wordRect = span.getBoundingClientRect();
                const wordCenter = (wordRect.top + wordRect.bottom) / 2;
                let wordProgress = 0;
                if (wordCenter < screenCenter) {
                    wordProgress = 1;
                } else if (wordRect.top < viewportHeight) {
                    wordProgress = 1 - (wordCenter - screenCenter) / screenCenter;
                    wordProgress = Math.max(0, Math.min(1, wordProgress));
                }
                const [r, g, b] = startColor.map((start, i) =>
                    Math.round(start + (endColor[i] - start) * wordProgress)
                );
                span.style.color = `rgb(${r}, ${g}, ${b})`;
            }
        });
    }

    setupStatsCounter() {
        // Stats counter animation
        const statNumbers = this.el.querySelectorAll(".stat-number");
        if (!statNumbers.length) {
            return;
        }
        const countedNumbers = new Set();
        const originalTexts = [...statNumbers].map((stat) => stat.textContent);
        this.registerCleanup(() => {
            statNumbers.forEach((stat, i) => (stat.textContent = originalTexts[i]));
        });
        this.addListener(window, "scroll", () => {
            const viewportHeight = window.innerHeight;
            for (const stat of statNumbers) {
                const statRect = stat.getBoundingClientRect();
                if (statRect.top < viewportHeight && statRect.bottom > 0 && !countedNumbers.has(stat)) {
                    countedNumbers.add(stat);
                    this.animateStat(stat);
                }
            }
        });
    }

    animateStat(stat) {
        const text = stat.textContent;
        const finalValue = text.includes("k") ? parseFloat(text) * 1000 : parseInt(text, 10);
        const duration = 2000;
        const startTime = Date.now();
        const animate = () => {
            const progress = Math.min((Date.now() - startTime) / duration, 1);
            const currentValue = Math.floor(finalValue * progress);
            if (progress >= 1) {
                stat.textContent = text;
            } else if (text.includes("k")) {
                stat.textContent = (currentValue / 1000).toFixed(1) + "k";
            } else if (text.includes("+")) {
                stat.textContent = currentValue + "+";
            } else {
                stat.textContent = currentValue;
            }
            if (progress < 1) {
                this.waitForAnimationFrame(animate);
            }
        };
        animate();
    }
}

registry.category("public.interactions").add("theme_modern_portfolio.layout", ModernPortfolioLayout);
