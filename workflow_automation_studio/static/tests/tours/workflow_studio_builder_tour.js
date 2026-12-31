import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("workflow_studio_builder_tour", {
    steps: () => [
        {
            content: "The builder draws the workflow steps",
            trigger: ".o_workflow_studio_card_delay",
        },
        {
            content: "Container steps show their branches",
            trigger: ".o_workflow_studio_branch_label_yes",
        },
        {
            content: "Open the first add menu",
            trigger: ".o_workflow_studio_sequence .o_workflow_studio_add:first",
            run: "click",
        },
        {
            content: "Add a Stop step",
            trigger: ".o-dropdown-item:contains(Stop)",
            run: "click",
        },
        {
            content: "Delete the new Stop step",
            trigger: ".o_workflow_studio_card_stop .o_workflow_studio_card_tools .text-danger",
            run: "click",
        },
        {
            content: "Confirm the deletion",
            trigger: ".modal .modal-footer .btn-danger",
            run: "click",
        },
        {
            content: "The Stop step is gone",
            trigger: ".o_workflow_studio_sequence:not(:has(.o_workflow_studio_card_stop))",
        },
        {
            content: "Preview the path of a record",
            trigger: ".o_workflow_studio_toolbar button:contains(Preview Path)",
            run: "click",
        },
        {
            content: "Pick the test contact",
            trigger: ".modal .o_data_row .o_data_cell:contains(Tour contact)",
            run: "click",
        },
        {
            content: "The preview highlights the path",
            trigger: ".o_workflow_studio_preview_note:contains(Tour contact)",
        },
        {
            content: "The preview walks past the delay and evaluates the condition",
            trigger: ".o_workflow_studio_card_condition.o_workflow_studio_preview_ok",
        },
    ],
});

registry.category("web_tour.tours").add("workflow_studio_new_workflow_tour", {
    steps: () => [
        {
            content: "Name the workflow",
            trigger: ".o_field_widget[name='name'] input",
            run: "edit Tour workflow",
        },
        {
            content: "Choose the model",
            trigger: ".o_field_widget[name='model_id'] input",
            run: "edit Contact",
        },
        {
            content: "Select Contact",
            trigger: ".o-autocomplete--dropdown-item:contains(Contact)",
            run: "click",
        },
        {
            content: "Open the trigger list",
            trigger: ".o_field_widget[name='trigger'] input",
            run: "click",
        },
        {
            content: "Choose On create",
            trigger: ".o_select_menu_item:contains(On create)",
            run: "click",
        },
        {
            content: "The builder asks to save first",
            trigger: ".o_workflow_studio_empty",
        },
        {
            content: "Save the workflow",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Once saved, the builder offers to add steps without reloading",
            trigger: ".o_workflow_studio_sequence .o_workflow_studio_add",
        },
    ],
});
