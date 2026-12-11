
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class FashionInstaShopping extends Interaction {
    static selector = "._insta_shopping";

    async willStart() {
        this.content = await this.waitFor(rpc("/get_insta_shopping", {}));
    }

    start() {
        this.renderContent(this.content);
    }

    async loadContent(params) {
        const content = await this.waitFor(rpc("/get_insta_shopping", params));
        this.renderContent(content);
    }

    renderContent(content) {
        this.removeChildren(this.el);
        const container = document.createElement("div");
        container.innerHTML = content;
        for (const child of [...container.children]) {
            this.insert(child);
        }
    }
}

registry.category("public.interactions").add("theme_fasion.insta_shopping_snippet", FashionInstaShopping);
