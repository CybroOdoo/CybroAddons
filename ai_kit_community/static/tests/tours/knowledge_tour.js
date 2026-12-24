import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_knowledge_tour", {
    steps: () => [
        {
            trigger: ".o_ai_kit_community_systray button",
            run: "click",
        },
        {
            content: "Ground the answer on a knowledge collection",
            trigger: ".o_ai_kit_community_collection",
            run: "selectByLabel Handbook",
        },
        {
            trigger: ".o_ai_kit_community_input",
            run: "edit How long can a customer return a product?",
        },
        {
            trigger: ".o_ai_kit_community_send:enabled",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_answer:contains(thirty days)",
        },
        {
            content: "The answer lists the source it cites",
            trigger: ".o_ai_kit_community_citation:contains([1]):contains(Returns contact):contains(Handbook)",
            run: "click",
        },
        {
            content: "The citation opens the record it comes from",
            trigger: ".o_form_view .o_field_widget[name=name] input:value(Returns contact), .o_form_view .o_field_widget[name=name] textarea:value(Returns contact)",
        },
    ],
});
