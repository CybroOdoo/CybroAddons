import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

/** Back-to-top button. */
export class BackToTop extends Interaction {
    static selector = "#wrapwrap";
    dynamicContent = {
        "#back-to-top": {
            "t-on-click.prevent": () => window.scrollTo({ top: 0, behavior: "smooth" }),
        },
    };
}

registry.category("public.interactions").add("theme_blast.back_to_top", BackToTop);
