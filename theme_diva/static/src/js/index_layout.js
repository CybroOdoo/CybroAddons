/** @odoo-module **/
import { registry } from "@web/core/registry";
import { DivaOwlCarousel } from "./utils";

export class DivaTestimonialCarousel extends DivaOwlCarousel {
    static selector = "#slide-testimonal";
    static carouselOptions = {
        margin: 0,
        center: true,
        loop: true,
        nav: false,
        lazyLoad: true,
        smartSpeed: 450,
        autoplay: false,
        autoplayHoverPause: true,
        dots: true,
        responsiveClass: true,
        responsive: {
            0: { items: 1 },
            768: { items: 2, margin: 15 },
            1000: { items: 3 },
        },
    };
}

export class DivaSingleItemCarousel extends DivaOwlCarousel {
    static selector = "#owl-theme3";
    static carouselOptions = {
        items: 1,
        loop: true,
        margin: 30,
        stagePadding: 0,
        smartSpeed: 450,
        autoplay: false,
        lazyLoad: true,
        autoplayHoverPause: true,
        dots: true,
        nav: false,
    };
}

export class DivaBrandCarousel extends DivaOwlCarousel {
    static selector = "#owl-theme4";
    static carouselOptions = {
        items: 5,
        loop: true,
        margin: 30,
        stagePadding: 0,
        smartSpeed: 450,
        autoplay: false,
        lazyLoad: true,
        autoplayHoverPause: false,
        dots: false,
        nav: false,
        responsiveClass: true,
        responsive: {
            0: { items: 2 },
            768: { items: 3 },
            1000: { items: 4 },
        },
    };
}

registry.category("public.interactions").add("theme_diva.testimonial_carousel", DivaTestimonialCarousel);
registry.category("public.interactions").add("theme_diva.single_item_carousel", DivaSingleItemCarousel);
registry.category("public.interactions").add("theme_diva.brand_carousel", DivaBrandCarousel);
