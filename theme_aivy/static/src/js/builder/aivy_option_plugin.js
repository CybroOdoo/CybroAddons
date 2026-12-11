/**
 * Aivy builder plugin: makes the items of the Aivy list snippets movable
 * (and so duplicable and removable) in the website builder, and provides
 * the actions of the pricing options that write values into the snippet.
 */
import { BuilderAction } from "@html_builder/core/builder_action";
import { SNIPPET_SPECIFIC } from "@html_builder/utils/option_sequence";
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";
import { AivyContactFormAction, AivyContactFormOption } from "./aivy_contact_form_option";
import {
    AivyHeroOption,
    AivyTickerOption,
    AivyPricingOption,
    AivyPlanOption,
    AivyPlanYearlyOption,
    AivyStatsOption,
    AivyPortfolioOption,
    AivyAccordionOption,
    AivyAccordionItemOption,
    AivyPageHeadOption,
    AivyWalkthroughOption,
    AivyFeatureCaseOption,
    AivyWorkFilterOption,
    AivyWorkFilterItemOption,
    AivyServiceIndexOption,
    AivyButtonArrowOption,
} from "./aivy_options";

export class AivyOptionPlugin extends Plugin {
    static id = "aivyOption";
    /** @type {import("plugins").WebsiteResources} */
    resources = {
        builder_options: [
            AivyHeroOption,
            AivyTickerOption,
            AivyPricingOption,
            AivyPlanOption,
            AivyPlanYearlyOption,
            AivyStatsOption,
            AivyPortfolioOption,
            AivyAccordionOption,
            AivyAccordionItemOption,
            AivyPageHeadOption,
            AivyWalkthroughOption,
            AivyFeatureCaseOption,
            AivyWorkFilterOption,
            AivyWorkFilterItemOption,
            AivyServiceIndexOption,
            AivyContactFormOption,
            AivyButtonArrowOption,
        ].map((option) => withSequence(SNIPPET_SPECIFIC, option)),
        builder_actions: {
            AivyDiscountAction,
            AivyMonthlyNoteAction,
            AivyContactFormAction,
        },
        is_movable_selector: [
            {
                selector: ".s_aivy_accordion_item, .s_aivy_walkthrough_step, .s_aivy_service_row",
                direction: "vertical",
            },
            {
                selector: ".s_aivy_marquee_item:not(.s_aivy_marquee_clone)",
                direction: "horizontal",
            },
        ],
    };
}

/**
 * "Yearly Discount" option: stores the discount used by the pricing
 * interaction to compute the yearly prices, and writes it in the "Save x%"
 * badge of the billing switch.
 */
export class AivyDiscountAction extends BuilderAction {
    static id = "aivyDiscount";

    getValue({ editingElement }) {
        return editingElement.dataset.discount || "0";
    }

    apply({ editingElement, value }) {
        const discount = Math.min(Math.max(parseFloat(value) || 0, 0), 100);
        editingElement.dataset.discount = String(discount);
        for (const badgeEl of editingElement.querySelectorAll(".s_aivy_pricing_save_value")) {
            badgeEl.textContent = String(discount);
        }
    }
}

/**
 * "Monthly Note" option: the monthly billing note is the text displayed
 * under every plan price, so the option writes it in all the plans at once.
 */
export class AivyMonthlyNoteAction extends BuilderAction {
    static id = "aivyMonthlyNote";

    getValue({ editingElement }) {
        return editingElement.querySelector(".s_aivy_plan_note")?.textContent.trim() || "";
    }

    apply({ editingElement, value }) {
        for (const noteEl of editingElement.querySelectorAll(".s_aivy_plan_note")) {
            noteEl.textContent = value;
        }
    }
}

registry.category("website-plugins").add(AivyOptionPlugin.id, AivyOptionPlugin);
