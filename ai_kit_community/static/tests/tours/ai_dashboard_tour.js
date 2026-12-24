import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ai_kit_community_dashboard_tour", {
    steps: () => [
        {
            content: "The dashboard shows the user's own figures",
            trigger: ".o_ai_kit_community_dashboard [data-figure=my_requests]",
        },
        {
            content: "and, for a manager, the company's with a chart",
            trigger: ".o_ai_kit_community_dashboard_team .o_ai_kit_community_dashboard_chart canvas",
        },
        {
            trigger: ".o_ai_kit_community_dashboard_period[data-period='7']",
            run: "click",
        },
        {
            trigger: ".o_ai_kit_community_dashboard_period[data-period='7'].active",
        },
        {
            content: "A figure opens the list behind it",
            trigger: "[data-figure=requests]",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row",
        },
    ],
});
