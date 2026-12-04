/**
 * Nestora in the website builder: the cards of the Nestora grids can be moved
 * inside their grid, as any other column.
 */
import { registry } from "@web/core/registry";
import { Plugin } from "@html_editor/plugin";

export class NestoraBuilderPlugin extends Plugin {
    static id = "nestoraBuilder";
    resources = {
        is_movable_selectors: [
            {
                selector:
                    ".o_nestora_coll_grid > *, .o_nestora_edit_grid > *, " +
                    ".o_nestora_stat_grid > *, .o_nestora_rule_list > *, " +
                    ".o_nestora_mat_list > *, .s_nestora_categories ol > *",
                direction: "horizontal",
            },
        ],
    };
}

registry.category("website-plugins").add(NestoraBuilderPlugin.id, NestoraBuilderPlugin);
