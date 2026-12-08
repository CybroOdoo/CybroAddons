import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

class ElectronestBaseSlider extends Interaction {
    setup() {
        this.swiper = null;
    }

    getSwiperOptions() {
        return {
            autoplay: {
                delay: 2500,
                disableOnInteraction: false,
            },
            spaceBetween: 10,
            loop: true,
            speed: 1000,
            pagination: {
                el: ".swiper-pagination",
                clickable: true,
            },
        };
    }

    start() {
        if (typeof Swiper !== "undefined") {
            this.swiper = new Swiper(this.el, this.getSwiperOptions());
        }
    }

    destroy() {
        this.swiper?.destroy(true, true);
        this.swiper = null;
    }
}

export class ElectronestHeroSlider extends ElectronestBaseSlider {
    static selector = ".heroswiper";
}

export class ElectronestAddSlider extends ElectronestBaseSlider {
    static selector = ".addswiper";

    getSwiperOptions() {
        return {
            ...super.getSwiperOptions(),
            navigation: {
                nextEl: ".swiper-button-next",
                prevEl: ".swiper-button-prev",
            },
        };
    }
}

export class ElectronestRecentSlider extends ElectronestBaseSlider {
    static selector = ".recentswiper";

    getSwiperOptions() {
        return {
            ...super.getSwiperOptions(),
            slidesPerView: 5,
            navigation: {
                nextEl: ".swiper-button-next",
                prevEl: ".swiper-button-prev",
            },
            breakpoints: {
                0: { slidesPerView: 1 },
                425: { slidesPerView: 2 },
                576: { slidesPerView: 2 },
                768: { slidesPerView: 3 },
                992: { slidesPerView: 4 },
                1200: { slidesPerView: 5 },
            },
        };
    }
}

export class ElectronestMegaMenu extends Interaction {
    static selector = "#mytab";
    dynamicContent = {
        ".nav-link": {
            "t-on-mouseenter": this.onTabHover,
            "t-on-click": this.onTabClick,
        },
    };

    onTabHover(ev) {
        const currentTab = ev.currentTarget;
        const container = this.el.closest(".drop-sec") || document;
        for (const tab of this.el.querySelectorAll(".nav-link")) {
            tab.classList.remove("active");
        }
        currentTab.classList.add("active");
        const targetSelector = currentTab.getAttribute("data-bs-target");
        for (const pane of container.querySelectorAll(".tab-pane")) {
            pane.classList.remove("show", "active");
        }
        if (targetSelector) {
            container.querySelector(targetSelector)?.classList.add("show", "active");
        }
    }

    onTabClick(ev) {
        const href = ev.currentTarget.getAttribute("data-href");
        if (href) {
            window.location.href = href;
        }
    }
}

export class ElectronestNewsletter extends Interaction {
    static selector = ".o_electronest_newsletter_form";
    dynamicContent = {
        _root: {
            "t-on-submit": this.onSubmit,
        },
    };

    onSubmit(ev) {
        ev.preventDefault();
        const emailInput = this.el.querySelector('input[type="email"]');
        const email = emailInput ? emailInput.value.trim() : "";
        if (!email || !emailInput.checkValidity()) {
            this.services.notification.add("Please enter a valid email address.", {
                type: "warning",
            });
            return;
        }
        this.services.notification.add(
            `Subscribed ${email} for Electronest updates.`,
            { type: "success" }
        );
        emailInput.value = "";
    }
}

registry.category("public.interactions").add("theme_electronest.hero_slider", ElectronestHeroSlider);
registry.category("public.interactions").add("theme_electronest.add_slider", ElectronestAddSlider);
registry.category("public.interactions").add("theme_electronest.recent_slider", ElectronestRecentSlider);
registry.category("public.interactions").add("theme_electronest.mega_menu", ElectronestMegaMenu);
registry.category("public.interactions").add("theme_electronest.newsletter", ElectronestNewsletter);
