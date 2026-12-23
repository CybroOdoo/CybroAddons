import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class KidsCareApp extends Interaction {
    static selector = "body";
    dynamicContent = {
        "#toggle-nav": { "t-on-click.prevent": this.toggleNav },
    };
    toggleNav() {
        this.el.querySelector(".nav-bar")?.classList.toggle("active");
    }
}
registry.category("public.interactions").add("theme_kids_care.app", KidsCareApp);
