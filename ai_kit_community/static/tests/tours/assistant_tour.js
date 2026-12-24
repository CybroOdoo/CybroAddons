import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_assistant_tour", {
    steps: () => [
        {
            content: "Open the assistant from the top bar",
            trigger: ".o_ai_kit_community_systray button",
            run: "click",
        },
        {
            content: "The open contact is offered as context",
            trigger: ".o_ai_kit_community_context:contains(Context Partner)",
        },
        {
            content: "Ask a question about it",
            trigger: ".o_ai_kit_community_input",
            run: "edit Summarise this contact",
        },
        {
            trigger: ".o_ai_kit_community_send:enabled",
            run: "click",
        },
        {
            content: "The answer is rendered as formatted text",
            trigger: ".o_ai_kit_community_answer strong:contains(short)",
        },
        {
            content: "Log the answer as an internal note",
            trigger: ".o_ai_kit_community_log_note",
            run: "click",
        },
        {
            content: "The note appears in the chatter",
            trigger: ".o-mail-Chatter .o-mail-Message:contains(Here is a short summary.)",
        },
        {
            content: "The conversation is kept in the history",
            trigger: ".o_ai_kit_community_history",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_history_open:contains(Summarise this contact)",
        },
        {
            trigger: ".o_ai_kit_community_close",
            run: "click",
        },
        {
            trigger: "body:not(.o_ai_kit_community_open)",
        },
    ],
});
