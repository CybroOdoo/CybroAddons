/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { getScrollingElement, getScrollingTarget } from "@web/core/utils/scrolling";

/** Header helpers of the Diva navigation bars. */
export class DivaNavbar extends Interaction {
    static selector = "#wrapwrap";
    dynamicContent = {
        _window: { "t-on-resize": this.fixHeight },
        ".navbar .navbar-toggler": { "t-on-click": this.fixHeight },
        ".navbar-toggler, .overlay": { "t-on-click": this.toggleMobileMenu },
    };

    start() {
        this.fixHeight();
    }

    fixHeight() {
        const maxHeight = `${document.documentElement.clientHeight - 150}px`;
        for (const nav of this.el.querySelectorAll(".navbar-nav")) {
            nav.style.maxHeight = maxHeight;
        }
    }

    toggleMobileMenu() {
        for (const el of this.el.querySelectorAll(".mobileMenu, .overlay")) {
            el.classList.toggle("open");
        }
    }
}

registry.category("public.interactions").add("theme_diva.navbar", DivaNavbar);

/** Full screen loader shown at page load, removed after a short delay. */
export class DivaPreloader extends Interaction {
    static selector = "#preloader";

    start() {
        const body = this.el.ownerDocument.body;
        body.classList.add("no-scroll-y");
        this.registerCleanup(() => body.classList.remove("no-scroll-y"));
        this.waitForTimeout(() => {
            this.el.querySelector("#ctn-preloader")?.classList.add("loaded");
            body.classList.remove("no-scroll-y");
            this.waitForTimeout(() => this.el.remove(), 1000);
        }, 3000);
    }
}

/** The loader would hide the page in the website editor: keep it out of the way. */
export class DivaPreloaderEdit extends Interaction {
    static selector = "#preloader";

    start() {
        this.el.classList.add("d-none");
        this.registerCleanup(() => this.el.classList.remove("d-none"));
    }
}

/** "Back to top" button of the footer. */
export class DivaScrollTop extends Interaction {
    static selector = ".scroll-top";
    dynamicSelectors = {
        ...this.dynamicSelectors,
        _scrollingTarget: () => this.scrollingTarget,
    };
    dynamicContent = {
        _scrollingTarget: { "t-on-scroll": this.throttled(this.updateVisibility) },
        _root: { "t-on-click.prevent": this.scrollToTop },
    };

    setup() {
        this.scrollingElement = getScrollingElement(this.el.ownerDocument);
        this.scrollingTarget = getScrollingTarget(this.scrollingElement);
    }

    start() {
        this.updateVisibility();
    }

    updateVisibility() {
        this.el.style.display = this.scrollingElement.scrollTop > 100 ? "" : "none";
    }

    scrollToTop() {
        this.scrollingElement.scrollTo({ top: 0, behavior: "smooth" });
    }
}

/** Initialises the AOS (animate on scroll) library for the `data-aos` elements. */
export class DivaAos extends Interaction {
    static selector = "#wrapwrap";

    start() {
        if (window.AOS && this.el.querySelector("[data-aos]")) {
            window.AOS.init({ easing: "ease-in-quad", once: true });
        }
    }
}

registry.category("public.interactions").add("theme_diva.preloader", DivaPreloader);
registry.category("public.interactions.edit").add("theme_diva.preloader", {
    Interaction: DivaPreloaderEdit,
});
registry.category("public.interactions").add("theme_diva.scroll_top", DivaScrollTop);
registry.category("public.interactions").add("theme_diva.aos", DivaAos);
