/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ZenDarkNavigation extends Interaction {
    static selector = "header#top";
    dynamicContent = {
        "#top_menu_collapse": {
            "t-on-show.bs.collapse": this.openMenu,
            "t-on-hide.bs.collapse": this.closeMenu,
        },
    };

    openMenu() {
        this.el.querySelector("#menu-bar")?.classList.add("change");
    }

    closeMenu() {
        this.el.querySelector("#menu-bar")?.classList.remove("change");
    }
}

registry.category("public.interactions").add("theme_zen_dark.navigation", ZenDarkNavigation);
