import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/** Testimonial snippet: loads published partner feedback and inits Owl Carousel. */
export class Testimonial extends Interaction {
    static selector = ".testiomnial";

    async willStart() {
        this.html = await rpc("/get_testimonial", {});
    }

    start() {
        if (!this.html) {
            return;
        }
        this.el.innerHTML = this.html;
        const $carousel = window.jQuery(this.el).find("#testi");
        $carousel.owlCarousel({
            items: 1,
            loop: true,
            margin: 40,
            stagePadding: 30,
            smartSpeed: 450,
            autoplay: true,
            autoplayTimeout: 5000,
            autoplayHoverPause: true,
            dots: true,
            nav: true,
            navText: [
                '<span class="oi" data-icon="chevron_backward" aria-hidden="true"></span>',
                '<span class="oi" data-icon="chevron_forward" aria-hidden="true"></span>',
            ],
        });
        this.registerCleanup(() => $carousel.trigger("destroy.owl.carousel"));
    }
}

registry.category("public.interactions").add("theme_blast.testimonial", Testimonial);
