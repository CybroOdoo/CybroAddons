/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

/**
 * Page-level Velora interactions. Kept separate from header.js so header,
 * navigation and global scroll controls can evolve independently.
 */
publicWidget.registry.VeloraPageInteractions = publicWidget.Widget.extend({
    selector: "#wrapwrap",

    events: {
        "click .accordion-header": "_onToggleAccordion",
    },

    start() {
        this._initScrollReveal();
        return this._super(...arguments);
    },

    destroy() {
        this.revealObserver?.disconnect();
        return this._super(...arguments);
    },

    _onToggleAccordion(ev) {
        const header = ev.currentTarget;
        const panel = header.nextElementSibling;
        const isOpen = header.getAttribute("aria-expanded") === "true";

        this.el.querySelectorAll(".accordion-header").forEach((otherHeader) => {
            otherHeader.setAttribute("aria-expanded", "false");
            const otherPanel = otherHeader.nextElementSibling;
            if (otherPanel) {
                otherPanel.style.maxHeight = null;
                otherPanel.style.paddingBottom = "0";
            }
        });

        if (!isOpen && panel) {
            header.setAttribute("aria-expanded", "true");
            panel.style.maxHeight = `${panel.scrollHeight}px`;
        }
    },

    _initScrollReveal() {
        const revealItems = this.el.querySelectorAll(".reveal");
        if (!("IntersectionObserver" in window)) {
            revealItems.forEach((item) => item.classList.add("in-view"));
            return;
        }

        this.revealObserver = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("in-view");
                    this.revealObserver.unobserve(entry.target);
                }
            });
        }, {
            threshold: 0.15,
            rootMargin: "0px 0px -50px 0px",
        });
        revealItems.forEach((item) => this.revealObserver.observe(item));
    },
});
