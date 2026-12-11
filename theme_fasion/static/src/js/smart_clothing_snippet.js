import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class FashionSmartClothing extends Interaction {
    static selector = "._fashion_smart_clothing";

    dynamicContent = {
        ".smart_clothing_category": {
            "t-on-click.prevent": this.onClickCategory,
        },
    };

    async onClickCategory(ev) {
        await this.loadContent({ current_id: Number(ev.currentTarget.dataset.order) });
    }

    async willStart() {
        this.content = await this.waitFor(rpc("/get_smart_clothing", {}));
    }

    start() {
        this.renderContent(this.content);
    }

    async loadContent(params) {
        const content = await this.waitFor(rpc("/get_smart_clothing", params));
        this.protectSyncAfterAsync(() => this.renderContent(content))();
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

registry.category("public.interactions").add("theme_fasion.smart_clothing_snippet", FashionSmartClothing);
