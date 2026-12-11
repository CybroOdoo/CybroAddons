/**
 * Option panels of the Aivy snippets: each class binds an option template of
 * aivy_options.xml to the elements it edits.
 */
import { BaseOptionComponent } from "@html_builder/core/utils";

export class AivyHeroOption extends BaseOptionComponent {
    static template = "theme_aivy.HeroOption";
    static selector = ".s_aivy_hero";
}

export class AivyTickerOption extends BaseOptionComponent {
    static template = "theme_aivy.TickerOption";
    static selector = ".s_aivy_ticker";
}

export class AivyPricingOption extends BaseOptionComponent {
    static template = "theme_aivy.PricingOption";
    static selector = ".s_aivy_pricing";
}

export class AivyPlanOption extends BaseOptionComponent {
    static template = "theme_aivy.PlanOption";
    static selector = ".s_aivy_pricing_col";
}

export class AivyPlanYearlyOption extends BaseOptionComponent {
    static template = "theme_aivy.PlanYearlyOption";
    static selector =
        ".s_aivy_pricing:not(.s_aivy_pricing_no_switch) .s_aivy_pricing_col";
}

export class AivyStatsOption extends BaseOptionComponent {
    static template = "theme_aivy.StatsOption";
    static selector = ".s_aivy_stats";
}

export class AivyPortfolioOption extends BaseOptionComponent {
    static template = "theme_aivy.PortfolioOption";
    static selector = ".s_aivy_portfolio";
}

export class AivyAccordionOption extends BaseOptionComponent {
    static template = "theme_aivy.AccordionOption";
    static selector = ".s_aivy_services, .s_aivy_faq";
}

export class AivyAccordionItemOption extends BaseOptionComponent {
    static template = "theme_aivy.AccordionItemOption";
    static selector = ".s_aivy_accordion_item";
}

export class AivyPageHeadOption extends BaseOptionComponent {
    static template = "theme_aivy.PageHeadOption";
    static selector = ".s_aivy_page_head";
}

export class AivyWalkthroughOption extends BaseOptionComponent {
    static template = "theme_aivy.WalkthroughOption";
    static selector = ".s_aivy_walkthrough";
}

export class AivyFeatureCaseOption extends BaseOptionComponent {
    static template = "theme_aivy.FeatureCaseOption";
    static selector = ".s_aivy_feature_case";
}

export class AivyWorkFilterOption extends BaseOptionComponent {
    static template = "theme_aivy.WorkFilterOption";
    static selector = ".s_aivy_work_filter";
}

export class AivyWorkFilterItemOption extends BaseOptionComponent {
    static template = "theme_aivy.WorkFilterItemOption";
    static selector = ".s_aivy_work_filter_item";
}

export class AivyServiceIndexOption extends BaseOptionComponent {
    static template = "theme_aivy.ServiceIndexOption";
    static selector = ".s_aivy_service_index";
}

export class AivyButtonArrowOption extends BaseOptionComponent {
    static template = "theme_aivy.ButtonArrowOption";
    static selector = "a.btn";
    static exclude = ".s_website_form_send, [data-oe-xpath]";
}
