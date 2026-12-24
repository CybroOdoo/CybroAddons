import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_search_tour", {
    steps: () => [
        {
            content: "Several contacts are listed",
            trigger: ".o_data_row:contains(Second Search Partner)",
        },
        {
            trigger: ".o_cp_action_menus .dropdown-toggle",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_search_menu",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_search_input",
            run: "edit contacts whose name contains context, by country",
        },
        {
            trigger: ".o_ai_kit_community_search_apply:enabled",
            run: "click",
        },
        {
            content: "The question became a filter in the search bar",
            trigger: ".o_searchview_facet",
        },
        {
            content: "and a grouping",
            trigger: ".o_group_header",
        },
        {
            content: "Only the matching contact is left",
            trigger: ".o_content:not(:contains(Second Search Partner))",
        },
        {
            content: "The filter can be removed like any other",
            trigger: ".o_searchview_facet .o_facet_remove",
            run: "click",
        },
    ],
});

registry.category("web_tour.tours").add("ai_kit_community_smart_field_tour", {
    steps: () => [
        {
            content: "The badge sits next to the field",
            trigger: ".o_ai_kit_community_smart[data-field=function]:contains(AI can fill this)",
        },
        {
            trigger: ".o_ai_kit_community_smart_generate",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_smart:contains(Filled by AI)",
        },
        {
            content: "The form shows the generated value",
            trigger: ".o_field_widget[name=function] input:value(Buyer)",
        },
        {
            trigger: ".o_ai_kit_community_smart_lock:contains(Lock)",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_smart_locked",
        },
        {
            trigger: ".o_ai_kit_community_smart_lock:contains(Unlock)",
        },
    ],
});
