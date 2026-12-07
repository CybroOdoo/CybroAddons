import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class Trending extends Interaction {
    static selector = ".trending";

    async willStart() {
        this.html = await this.waitFor(rpc("/get_trending_product", {}));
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

registry.category("public.interactions").add("theme_silon.trending", Trending);
