import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

export class AssistantSystray extends Component {
    static template = "ai_kit_community.AssistantSystray";

    setup() {
        this.assistant = useService("ai_kit_community.assistant");
        useHotkey("alt+shift+a", () => this.assistant.toggle(), { global: true });
    }
}

registry.category("systray").add(
    "ai_kit_community.AssistantSystray",
    {
        Component: AssistantSystray,
        isDisplayed: () => Boolean(session.ai_kit_community_enabled),
    },
    { sequence: 30 }
);
