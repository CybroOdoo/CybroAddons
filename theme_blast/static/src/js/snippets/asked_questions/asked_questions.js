import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/** Fetches dynamic FAQ content and renders it in the `.faq` container. */
export class AskedQuestions extends Interaction {
    static selector = ".faq";

    async willStart() {
        this.html = await rpc("/get_asked_questions", {});
    }

    start() {
        if (this.html) {
            this.el.innerHTML = this.html;
        }
    }
}

registry.category("public.interactions").add("theme_blast.asked_questions", AskedQuestions);
