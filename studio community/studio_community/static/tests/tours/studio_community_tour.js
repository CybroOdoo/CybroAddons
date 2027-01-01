import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("studio_community_tour", {
    steps: () => [
        {
            content: "Start a new app",
            trigger: ".o_studio_community_quick_action:contains(New app)",
            run: "click",
        },
        {
            content: "Name the app",
            trigger: ".o_studio_community_app_dialog input[type=text]:eq(0)",
            run: "edit Tour Library",
        },
        {
            content: "Name its model",
            trigger: ".o_studio_community_app_dialog input[type=text]:eq(1)",
            run: "edit Tour Book",
        },
        {
            content: "Create the app",
            trigger: ".modal-footer button:contains(Create app)",
            run: "click",
        },
        {
            content: "The editor opens on the views of the new model",
            trigger: ".o_studio_community_crumb:contains(Tour Book)",
        },
        {
            content: "Switch to the form view",
            trigger: ".o_studio_community_view_switcher button:contains(Form)",
            run: "click",
        },
        {
            content: "Add a text field",
            trigger: ".o_studio_community_form",
        },
        {
            trigger: ".o_studio_community_tile:contains(Text)",
            run: "click",
        },
        {
            content: "Select the new field",
            trigger: ".o_studio_community_field:contains(New Text)",
            run: "click",
        },
        {
            content: "Rename it",
            trigger: ".o_studio_community_properties input[type=text]:eq(0)",
            run: "edit Author && press Tab",
        },
        {
            content: "The field is renamed on the canvas",
            trigger: ".o_studio_community_field:contains(Author)",
        },
        {
            content: "Undo is available",
            trigger: ".o_studio_community_history_buttons button[aria-label=Undo]:enabled",
        },
        {
            content: "Go to the menu editor",
            trigger: ".o_studio_community_nav button:contains(Menus)",
            run: "click",
        },
        {
            content: "The new app is listed",
            trigger: ".o_studio_community_app_list .o_studio_community_field_item:contains(Tour Library)",
            run: "click",
        },
        {
            content: "Its menu opens the new model",
            trigger: ".o_studio_community_menu_row:contains(Tour Book)",
        },
        {
            content: "Back to the home screen, where the changes are listed",
            trigger: ".o_studio_community_nav button:contains(Home)",
            run: "click",
        },
        {
            trigger: ".o_studio_community_timeline li:contains(App Tour Library created)",
        },
    ],
});
