import { patch } from "@web/core/utils/patch";
import { CarouselSlider } from "@website/interactions/carousel/carousel_slider";

function initializeIndicatorSelection(carousel) {
    if (!carousel.closest(".section-banner, [data-snippet='theme_kids_care.product_spotlight_snippet']")) return;
    const indicators = carousel.querySelectorAll(".carousel-indicators button");
    if (!indicators.length || carousel.querySelector(".carousel-indicators button[aria-selected='true']")) return;
    const active = carousel.querySelector(".carousel-indicators button.active") || indicators[0];
    for (const indicator of indicators) {
        indicator.setAttribute("role", "tab");
        indicator.setAttribute("aria-selected", String(indicator === active));
    }
}

// Stored snippets may still contain the old Bootstrap-only indicator markup.
// Initialize its selection before the native Odoo 20 handler reads it.
patch(CarouselSlider.prototype, {
    setup() {
        initializeIndicatorSelection(this.el);
        super.setup();
    },
    onSlidCarousel(ev) {
        initializeIndicatorSelection(this.el);
        return super.onSlidCarousel(ev);
    },
});
