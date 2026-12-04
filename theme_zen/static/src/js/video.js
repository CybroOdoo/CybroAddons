/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ZenVideo extends Interaction {
    static selector = ".zen-video";
    dynamicContent = {
        "[data-fancybox]": { "t-on-click": this.openVideo },
        ".zen-video-close": { "t-on-click": this.closeVideo },
        ".zen-video-dialog": { "t-on-close": this.stopVideo },
    };

    openVideo(ev) {
        ev.preventDefault();
        const id = new URL(ev.currentTarget.href).searchParams.get("v");
        if (!/^[\w-]{11}$/.test(id || "")) return;
        const dialog = this.el.querySelector(".zen-video-dialog");
        this.el.querySelector("iframe").src = `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
        dialog.showModal();
    }

    closeVideo() {
        this.el.querySelector(".zen-video-dialog")?.close();
    }

    stopVideo() {
        this.el.querySelector("iframe")?.removeAttribute("src");
    }

    destroy() {
        this.closeVideo();
        this.stopVideo();
    }
}

registry.category("public.interactions").add("theme_zen.video", ZenVideo);
