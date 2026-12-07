import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class Featured extends Interaction {
    static selector = ".featured";

    async willStart() {
        this.html = await this.waitFor(rpc("/get_featured_product", {}));
    }

    start() {
        const template = document.createElement("template");
        template.innerHTML = this.html;
        this.removeChildren(this.el);
        for (const element of [...template.content.children]) {
            this.insert(element);
        }
    }
}

registry.category("public.interactions").add("theme_silon.featured", Featured);
