/**
 * Aivy marquee in the website builder: the strip keeps scrolling so the
 * "Speed" option can be previewed, and is rebuilt when tiles are added,
 * removed or moved.
 */
import { registry } from "@web/core/registry";
import { AivyMarquee } from "@theme_aivy/js/marquee";

export const AivyMarqueeEdit = (I) =>
    class extends I {
        getConfigurationSnapshot() {
            const originalEls = [...this.el.querySelectorAll(".s_aivy_marquee_item")].filter(
                (el) => !el.classList.contains("s_aivy_marquee_clone")
            );
            return JSON.stringify({
                base: super.getConfigurationSnapshot(),
                items: originalEls.length,
                first: originalEls[0]?.textContent.trim(),
            });
        }

        isImpactedBy(el) {
            return this.el.contains(el);
        }

        /**
         * Clones are only rebuilt when the interaction restarts in the
         * builder, so that resizing does not create history steps.
         */
        onResize() {}
    };

registry.category("public.interactions.edit").add("theme_aivy.marquee", {
    Interaction: AivyMarquee,
    mixin: AivyMarqueeEdit,
});
