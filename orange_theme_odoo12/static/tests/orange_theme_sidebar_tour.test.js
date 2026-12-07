/** @odoo-module */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("orange_theme_sidebar_tour", {
    steps: () => [
        {
            content: "Open the sidebar with the hamburger button",
            trigger: "#openSidebar",
            run: "click",
        },
        {
            content: "Sidebar is marked as opened",
            trigger: "#openSidebar.opened",
        },
        {
            content: "Sidebar lists the apps",
            trigger: "#sidebar_panel .sidebar_menu .o_app",
        },
        {
            content: "Close the sidebar again",
            trigger: "#openSidebar",
            run: "click",
        },
        {
            content: "Sidebar is closed",
            trigger: "#openSidebar:not(.opened)",
        },
    ],
});
