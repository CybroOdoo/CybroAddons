/**
 * Aivy walkthrough in the website builder: the rail is rebuilt when a stage
 * is added, removed, moved or renamed, or when the "Rail Title" option
 * changes.
 */
import { registry } from "@web/core/registry";
import { AivyWalkthrough } from "@theme_aivy/js/walkthrough";

export const AivyWalkthroughEdit = (I) =>
    class extends I {
        getConfigurationSnapshot() {
            return JSON.stringify({
                base: super.getConfigurationSnapshot(),
                stages: [...this.el.querySelectorAll(".s_aivy_walkthrough_step h3")].map((el) =>
                    el.textContent.trim()
                ),
            });
        }

        isImpactedBy(el) {
            return this.el.contains(el);
        }
    };

registry.category("public.interactions.edit").add("theme_aivy.walkthrough", {
    Interaction: AivyWalkthrough,
    mixin: AivyWalkthroughEdit,
});
