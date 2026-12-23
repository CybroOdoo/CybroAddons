/**
 * Nutivo in the website builder: registers the option panels of the product
 * grids, and lets the cards and items of the Nutivo grids be moved inside
 * their grid, as any other column.
 */
import { SNIPPET_SPECIFIC } from "@html_builder/utils/option_sequence";
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";
import { NutivoBestsellersOption, NutivoProductGridOption } from "./nutivo_options";

export class NutivoBuilderPlugin extends Plugin {
    static id = "nutivoBuilder";
    resources = {
        builder_options: [NutivoProductGridOption, NutivoBestsellersOption].map((option) =>
            withSequence(SNIPPET_SPECIFIC, option)
        ),
        is_movable_selector: [
            {
                selector:
                    ".nv-cat-row > *, .nv-festive-grid > *, .nv-stats-band > *, " +
                    ".nv-testi-track > *, .nv-process-grid > *, .nv-origin-grid > *, " +
                    ".nv-help-grid > *, .nv-perks__row > *",
                direction: "horizontal",
            },
            {
                selector: ".nv-timeline > *, .nv-faq__list > *",
                direction: "vertical",
            },
        ],
    };
}

registry.category("website-plugins").add(NutivoBuilderPlugin.id, NutivoBuilderPlugin);
