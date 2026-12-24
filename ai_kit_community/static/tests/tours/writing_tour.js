import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_writing_tour", {
    steps: () => [
        {
            content: "Open the notes of the contact",
            trigger: ".o_notebook .nav-link:contains(Notes)",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name=comment] .odoo-editor-editable",
            run: "click",
        },
        {
            content: "Call the writing tool from the powerbox",
            trigger: ".o_field_widget[name=comment] .odoo-editor-editable",
            async run(actions) {
                // Reproduce the events of a real "/" keystroke: the editor takes its restore
                // point on beforeinput and opens the powerbox on input.
                const keystroke = { inputType: "insertText", data: "/", bubbles: true };
                this.anchor.dispatchEvent(new InputEvent("beforeinput", keystroke));
                await actions.editor("/");
                this.anchor.dispatchEvent(new InputEvent("input", keystroke));
            },
        },
        {
            trigger: "div.o-we-powerbox .o-we-command:contains(Write with AI)",
            run: "click",
        },
        {
            content: "Describe the text to write",
            trigger: ".modal .o_ai_kit_community_writing_instruction",
            run: "edit A short welcome note",
        },
        {
            trigger: ".modal .o_ai_kit_community_writing_generate:enabled",
            run: "click",
        },
        {
            content: "The result is previewed before anything changes",
            trigger: ".modal .o_ai_kit_community_writing_result strong:contains(short)",
        },
        {
            trigger: ".modal .o_ai_kit_community_writing_insert:enabled",
            run: "click",
        },
        {
            content: "The text lands in the field, formatted",
            trigger: ".o_field_widget[name=comment] .odoo-editor-editable strong:contains(short)",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_saved",
        },
    ],
});
