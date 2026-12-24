import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_extraction_tour", {
    steps: () => [
        {
            content: "Say what kind of document it is",
            trigger: ".o_ai_kit_community_upload_template",
            run: "selectByLabel Business card",
        },
        {
            trigger: ".o_ai_kit_community_upload_text",
            run: "edit Jane Reader, Purchasing Director, Northwind Trading, jane.reader@northwind.example, Brussels",
        },
        {
            trigger: ".o_ai_kit_community_upload_read:enabled",
            run: "click",
        },
        {
            content: "The document stays visible next to what was read",
            trigger: ".o_ai_kit_community_review_document:contains(Northwind Trading)",
        },
        {
            trigger: ".o_ai_kit_community_review_notice:contains(Read by AI):contains(Nothing is saved until you press Create)",
        },
        {
            content: "A value the model was unsure about is pointed out",
            trigger: ".o_ai_kit_community_review_check[data-field=function] .badge:contains(Check)",
        },
        {
            content: "Correct it before anything is created",
            trigger: ".o_ai_kit_community_review_field[data-field=function] input",
            run: "edit Head of Purchasing",
        },
        {
            trigger: ".o_ai_kit_community_review_confirm",
            run: "click",
        },
        {
            content: "The new contact opens with the reviewed values",
            trigger: ".o_form_view .o_field_widget[name=function] input:value(Head of Purchasing)",
        },
    ],
});

registry.category("web_tour.tours").add("ai_kit_community_quick_action_tour", {
    steps: () => [
        {
            trigger: ".o_cp_action_menus .dropdown-toggle",
            run: "click",
        },
        {
            content: "Quick actions of the model are in the action menu",
            trigger: ".o_ai_kit_community_quick_action:contains(Find duplicates)",
            run: "click",
        },
        {
            content: "The assistant opens with the request about the open record",
            trigger: ".o_ai_kit_community_message_user:contains(Check whether this contact has duplicates)",
        },
        {
            trigger: ".o_ai_kit_community_message_user .badge:contains(Context Partner)",
        },
        {
            trigger: ".o_ai_kit_community_answer:contains(No duplicate found.)",
        },
    ],
});
