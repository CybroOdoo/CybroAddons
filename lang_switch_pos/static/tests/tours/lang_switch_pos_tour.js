import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as SelectionPopup from "@point_of_sale/../tests/generic_helpers/selection_popup_util";
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("lang_switch_pos_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            {
                isActive: ["desktop"],
                content: "Open the language list from the product screen",
                trigger: ".control-buttons .o_lang_switch_pos_btn:contains('Change Language')",
                run: "click",
            },
            {
                isActive: ["mobile"],
                content: "Switch to the order pane",
                trigger: ".btn-switchpane.review-button",
                run: "click",
            },
            {
                isActive: ["mobile"],
                content: "Open the Actions popup",
                trigger: ".mobile-more-button",
                run: "click",
            },
            {
                isActive: ["mobile"],
                content: "Open the language list from the Actions popup",
                trigger: ".modal .o_lang_switch_pos_btn:contains('Change Language')",
                run: "click",
            },
            {
                content: "The current language is not offered",
                trigger: `.modal:contains("Available Languages"):not(:has(.selection-item:contains("English (US)")))`,
            },
            SelectionPopup.has("French", { run: "click" }),
            {
                content: "The language list is closed",
                trigger: `body:not(:has(.modal:contains("Available Languages")))`,
            },
        ].flat(),
});
