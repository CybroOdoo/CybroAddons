import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_public_bot_tour", {
    steps: () => [
        {
            content: "A visitor opens the chat",
            trigger: ".o_ai_kit_community_bot_toggle",
            run: "click",
        },
        {
            content: "They are told it is an AI before writing",
            trigger: ".o_ai_kit_community_bot_notice:contains(AI assistant)",
        },
        {
            trigger: ".o_ai_kit_community_bot_input",
            run: "edit What are your opening hours?",
        },
        {
            trigger: ".o_ai_kit_community_bot_send:enabled",
            run: "click",
        },
        {
            content: "The answer comes from the knowledge collection, with its source",
            trigger: ".o_ai_kit_community_bot_text:contains(Monday to Friday)",
        },
        {
            trigger: ".o_ai_kit_community_bot_sources li:contains(Hours)",
        },
        {
            content: "They ask for a person",
            trigger: ".o_ai_kit_community_bot_person",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_bot_name",
            run: "edit Ada",
        },
        {
            trigger: ".o_ai_kit_community_bot_handoff_send",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_bot_messages:contains(A person of the team has been asked to join)",
        },
    ],
});
