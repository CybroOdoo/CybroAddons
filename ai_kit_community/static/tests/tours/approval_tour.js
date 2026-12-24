import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_approval_tour", {
    steps: () => [
        {
            trigger: ".o_ai_kit_community_systray button",
            run: "click",
        },
        {
            content: "Ask the assistant to change the open contact",
            trigger: ".o_ai_kit_community_input",
            run: "edit Make this contact a director",
        },
        {
            trigger: ".o_ai_kit_community_send:enabled",
            run: "click",
        },
        {
            content: "The change is shown before anything is saved",
            trigger: ".o_ai_kit_community_card_rows:contains(Job Position):contains(Buyer):contains(Director)",
        },
        {
            content: "The form still has the old value",
            trigger: ".o_field_widget[name=function] input:value(Buyer)",
        },
        {
            trigger: ".o_ai_kit_community_approve",
            run: "click",
        },
        {
            content: "The assistant continues after the approval",
            trigger: ".o_ai_kit_community_answer:contains(The contact is now a director.)",
        },
        {
            content: "The form behind the panel shows the new value",
            trigger: ".o_field_widget[name=function] input:value(Director)",
        },
        {
            content: "Undo the change from the card",
            trigger: ".o_ai_kit_community_undo",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_card .badge:contains(Undone)",
        },
        {
            trigger: ".o_field_widget[name=function] input:value(Buyer)",
        },
    ],
});
