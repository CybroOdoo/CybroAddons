/**
 * Option panels of the Nutivo product grids: each class binds an option
 * template of nutivo_options.xml to the snippets it edits.
 */
import { BaseOptionComponent } from "@html_builder/core/utils";

export class NutivoProductGridOption extends BaseOptionComponent {
    static template = "theme_nutivo.ProductGridOption";
    static selector = ".s_nutivo_bestsellers, .s_nutivo_hampers";
}

export class NutivoBestsellersOption extends BaseOptionComponent {
    static template = "theme_nutivo.BestsellersOption";
    static selector = ".s_nutivo_bestsellers";
}
