import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_assistant_builder_tour", {
    steps: () => [
        {
            content: "Start a new assistant",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name=name] input",
            run: "edit Returns Desk",
        },
        {
            trigger: ".o_field_widget[name=description] input",
            run: "edit Answers questions about returns",
        },
        {
            content: "Tell it what to do, in plain words",
            trigger: ".o_field_widget[name=instructions] textarea",
            run: "edit Answer questions about product returns. Be brief.",
        },
        {
            content: "Add a test before publishing",
            trigger: ".o_notebook .nav-link:contains(Tests)",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name=scenario_ids] .o_field_x2many_list_row_add button",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name=name] input",
            run: "edit Mentions the thirty days",
        },
        {
            trigger: ".modal .o_field_widget[name=prompt] textarea",
            run: "edit How long can I return a product?",
        },
        {
            trigger: ".modal .o_field_widget[name=check_ids] .o_field_x2many_list_row_add button",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name=check_ids] .o_selected_row [name=value] input",
            run: "edit thirty days",
        },
        {
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "Run the test",
            trigger: "button[name=action_run_scenarios]",
            run: "click",
        },
        {
            trigger: ".o_notification:contains(1 of 1 scenarios passed)",
        },
        {
            content: "Publish it",
            trigger: "button[name=action_publish]",
            run: "click",
        },
        {
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Published)",
        },
        {
            content: "Use it from the assistant panel",
            trigger: ".o_ai_kit_community_systray button",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_assistant",
            run: "selectByLabel Returns Desk",
        },
        {
            trigger: ".o_ai_kit_community_input",
            run: "edit How long can I return a product?",
        },
        {
            trigger: ".o_ai_kit_community_send:enabled",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_answer:contains(thirty days)",
        },
        {
            content: "The assistant of a conversation that started cannot be changed",
            trigger: ".o_ai_kit_community_assistant:disabled",
        },
    ],
});
