/**
 * Aivy work filter in the website builder: the filter bar is rebuilt when a
 * project category, the "All Label" option or the number of projects
 * changes.
 */
import { registry } from "@web/core/registry";
import { AivyWorkFilter } from "@theme_aivy/js/work_filter";

export const AivyWorkFilterEdit = (I) =>
    class extends I {
        getConfigurationSnapshot() {
            return JSON.stringify({
                base: super.getConfigurationSnapshot(),
                categories: [...this.el.querySelectorAll(".s_aivy_work_filter_item")].map(
                    (el) => el.dataset.category || ""
                ),
            });
        }

        isImpactedBy(el) {
            return this.el.contains(el);
        }
    };

registry.category("public.interactions.edit").add("theme_aivy.work_filter", {
    Interaction: AivyWorkFilter,
    mixin: AivyWorkFilterEdit,
});
