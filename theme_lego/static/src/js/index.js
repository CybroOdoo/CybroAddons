/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/** Banner slider (Owl Carousel jQuery plugin, bundled in theme_lego/static/lib/jquery). */
export class LegoSlider extends Interaction {
    static selector = ".owl-carousel";

    start() {
        const $ = window.jQuery;
        if (!$ || !$.fn.owlCarousel) {
            return;
        }
        $(this.el).owlCarousel({
            items: 1,
            loop: true,
            margin: 30,
            stagePadding: 30,
            smartSpeed: 450,
            autoplay: true,
            autoplayTimeout: 1000,
            autoplayHoverPause: true,
            dots: true,
            nav: true,
            navText: [
                '<i class="oi" data-icon="arrow_circle_left"></i>',
                '<i class="oi" data-icon="arrow_circle_right"></i>',
            ],
        });
        this.registerCleanup(() => $(this.el).trigger("destroy.owl.carousel"));
    }
}

registry.category("public.interactions").add("theme_lego.slider", LegoSlider);
