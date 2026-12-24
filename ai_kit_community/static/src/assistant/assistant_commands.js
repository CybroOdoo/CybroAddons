import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { getAssistant } from "./assistant_service";

registry.category("command_provider").add("ai_kit_community.assistant", {
    provide(options) {
        const assistant = getAssistant();
        if (!session.ai_kit_community_enabled || !assistant) {
            return [];
        }
        const question = (options.searchValue || "").trim();
        if (!question) {
            return [
                {
                    action: () => assistant.open(),
                    category: "default",
                    name: _t("Open the AI Kit assistant"),
                },
            ];
        }
        return [
            {
                action: () => assistant.open({ prompt: question, send: true, newConversation: true }),
                category: "default",
                name: _t("Ask AI Kit: %s", question),
            },
        ];
    },
});
