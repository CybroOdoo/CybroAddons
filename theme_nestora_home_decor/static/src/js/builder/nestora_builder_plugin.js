/**
 * Nestora in the website builder: the speed of the materials ticker, the
 * optional parts of the hero, and moving the cards of the Nestora grids inside
 * their grid, as any other column.
 */
import { BaseOptionComponent } from "@html_builder/core/utils";
import { SNIPPET_SPECIFIC } from "@html_builder/utils/option_sequence";
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";

export class NestoraTickerOption extends BaseOptionComponent {
    static template = "theme_nestora_home_decor.TickerOption";
    static selector = ".s_nestora_ticker";
}

export class NestoraHeroOption extends BaseOptionComponent {
    static template = "theme_nestora_home_decor.HeroOption";
    static selector = ".s_nestora_hero";
}

export class NestoraBuilderPlugin extends Plugin {
    static id = "nestoraBuilder";
    resources = {
        builder_options: [
            withSequence(SNIPPET_SPECIFIC, NestoraTickerOption),
            withSequence(SNIPPET_SPECIFIC, NestoraHeroOption),
        ],
        is_movable_selector: {
            selector:
                ".o_nestora_coll_grid > *, .o_nestora_edit_grid > *, " +
                ".o_nestora_stat_grid > *, .o_nestora_rule_list > *, " +
                ".o_nestora_mat_list > *, .s_nestora_categories ol > *",
            direction: "horizontal",
        },
    };
}

registry.category("website-plugins").add(NestoraBuilderPlugin.id, NestoraBuilderPlugin);
