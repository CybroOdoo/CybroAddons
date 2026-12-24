import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { PublicBot } from "./public_bot";

/** Mounts the chat window where the page layout placed the bot's anchor. */
export class PublicBotInteraction extends Interaction {
    static selector = ".o_ai_kit_community_bot";

    start() {
        this.mountComponent(this.el, PublicBot, {
            botId: Number(this.el.dataset.botId),
            name: this.el.dataset.name || "",
        });
    }
}

registry.category("public.interactions").add("ai_kit_community.public_bot", PublicBotInteraction);
