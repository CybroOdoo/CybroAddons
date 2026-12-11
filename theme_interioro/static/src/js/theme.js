/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

function initScroll({ el, containerSel, itemSel, speed, animName }) {
    const track = el.querySelector(containerSel);
    if (!track) return null;

    track.querySelectorAll("[data-dup]").forEach((node) => node.remove());
    track.style.animation = "";

    const originals = Array.from(track.querySelectorAll(`${itemSel}:not([data-dup])`));
    if (!originals.length) return null;

    originals.forEach((item) => {
        const clone = item.cloneNode(true);
        clone.dataset.dup = "1";
        clone.setAttribute("aria-hidden", "true");
        clone.querySelectorAll(".o_editable, .o_we_custom_image").forEach((node) => {
            node.classList.remove("o_editable", "o_we_custom_image");
        });
        track.appendChild(clone);
    });

    void track.offsetWidth;
    requestAnimationFrame(() => {
        const first = track.querySelector(itemSel);
        if (!first) return;
        const totalPx = originals.length * first.getBoundingClientRect().width;
        const duration = Math.max(5, Math.round(totalPx / speed));
        track.style.animation = `${animName} ${duration}s linear infinite`;
    });

    return track;
}

class InterioroMobileMenu extends Interaction {
    static selector = ".header";

    dynamicContent = {
        "#mobileToggle": { "t-on-click.prevent": this.toggleMenu },
        "#mobileClose": { "t-on-click.prevent": this.closeMenu },
        ".mobile-nav a": { "t-on-click": this.closeMenu },
    };

    start() {
        this.menu = document.getElementById("mobileMenu");
        this.toggle = document.getElementById("mobileToggle");
        this.addListener(document, "keydown", this.onKeydown);
        this.addListener(window, "scroll", this.onScroll, { passive: true });
        this.onScroll();
    }

    toggleMenu() {
        if (this.menu?.classList.contains("active")) {
            this.closeMenu();
        } else {
            this.menu?.removeAttribute("hidden");
            this.menu?.classList.add("active");
            this.toggle?.classList.add("active");
            document.body.classList.add("menu-open");
        }
    }

    closeMenu() {
        this.menu?.classList.remove("active");
        this.menu?.setAttribute("hidden", "hidden");
        this.toggle?.classList.remove("active");
        document.body.classList.remove("menu-open");
    }

    onKeydown(ev) {
        if (ev.key === "Escape") this.closeMenu();
    }

    onScroll() {
        this.el.classList.toggle("scrolled", window.scrollY > 10);
    }
}

class InterioroProductsCarousel extends Interaction {
    static selector = ".ipc-section";

    start() {
        this.track = initScroll({
            el: this.el,
            containerSel: ".ipc-reel",
            itemSel: ".ipc-card",
            speed: 90,
            animName: "ipc-slide",
        });
    }

    destroy() {
        this.track?.querySelectorAll("[data-dup]").forEach((node) => node.remove());
        if (this.track) this.track.style.animation = "";
        super.destroy();
    }
}

class InterioroBrandStrip extends Interaction {
    static selector = ".interioro-brand-strip";

    start() {
        this.track = initScroll({
            el: this.el,
            containerSel: ".ibs-track",
            itemSel: ".ibs-logo",
            speed: 45,
            animName: "ibs-scroll",
        });
    }

    destroy() {
        this.track?.querySelectorAll("[data-dup]").forEach((node) => node.remove());
        if (this.track) this.track.style.animation = "";
        super.destroy();
    }
}

const interactions = registry.category("public.interactions");
interactions.add("theme_interioro.mobile_menu", InterioroMobileMenu);
interactions.add("theme_interioro.products_carousel", InterioroProductsCarousel);
interactions.add("theme_interioro.brand_strip", InterioroBrandStrip);
