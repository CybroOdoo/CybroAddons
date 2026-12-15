import { registry } from "@web/core/registry";

function scrollPageTo(top) {
    const wrapwrap = document.querySelector("#wrapwrap");
    if (wrapwrap) {
        wrapwrap.scrollTop = top;
        wrapwrap.dispatchEvent(new Event("scroll"));
    }
    if (document.scrollingElement) {
        document.scrollingElement.scrollTop = top;
    }
    document.dispatchEvent(new Event("scroll"));
}

registry.category("web_tour.tours").add("theme_levelup_sticky_header", {
    steps: () => [
        {
            content: "Header is plain at the top of the page",
            trigger: "header.header_modern_light .navigation:not(.bg_white)",
        },
        {
            content: "Scroll down past 100px",
            trigger: "header.header_modern_light .navigation",
            run: () => scrollPageTo(600),
        },
        {
            content: "Header becomes sticky (bg_white, b_shadow, fadeInDown)",
            trigger: "header .navigation.bg_white.b_shadow.fadeInDown",
        },
        {
            content: "Scroll back to the top",
            trigger: "header .navigation.bg_white",
            run: () => scrollPageTo(0),
        },
        {
            content: "Sticky classes removed",
            trigger: "header .navigation:not(.bg_white):not(.b_shadow)",
        },
    ],
});

registry.category("web_tour.tours").add("theme_levelup_service_widgets", {
    steps: () => [
        {
            content: "First FAQ panel open by default",
            trigger: "#collapseOne.show",
        },
        {
            content: "Open the second FAQ item",
            trigger: "button[data-bs-target='#collapseTwo']",
            run: "click",
        },
        {
            content: "Second panel opens",
            trigger: "#collapseTwo.show",
        },
        {
            content: "First panel closes (shared data-bs-parent)",
            trigger: "#collapseOne:not(.show)",
        },
        {
            content: "Testimonial carousel starts on slide 1",
            trigger: "#serviceCarousel .carousel-item:nth-child(1).active",
        },
        {
            content: "Click next arrow",
            trigger: "#serviceCarousel .carousel-control-next",
            run: "click",
        },
        {
            content: "Carousel moves to slide 2",
            trigger: "#serviceCarousel .carousel-item:nth-child(2).active",
        },
    ],
});

registry.category("web_tour.tours").add("theme_levelup_smoke", {
    steps: () => [
        {
            content: "Theme header is present",
            trigger: "header.header_modern_light",
        },
        {
            content: "Theme footer is present",
            trigger: "#footer .footer",
        },
    ],
});
