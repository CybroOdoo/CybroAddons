
/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { markup } from "@odoo/owl";

export class SolarionSolutionsWidget extends Interaction {
    static selector = ".js_solarion_solutions_widget";

    setup() {
        this.targetEl =
            this.el.querySelector(".js_solutions_content") || this.el;

        this.solutionsData = null;
    }

    // ---------------------------------------------------------
    // Fetch solution data before starting the interaction
    // ---------------------------------------------------------

    async willStart() {
        try {
            this.solutionsData = await this.waitFor(
                rpc("/theme_solarion/get_solutions_data")
            );

            if (!this.solutionsData) {
                return;
            }

            const data = this.solutionsData;

            // Featured product description
            if (
                data.featured_product &&
                data.featured_product.description
            ) {
                data.featured_product.description = markup(
                    data.featured_product.description
                );
            }

            // Other product descriptions
            if (data.other_products) {
                data.other_products.forEach((product) => {
                    if (product.description) {
                        product.description = markup(
                            product.description
                        );
                    }
                });
            }
        } catch (error) {
            console.error(
                "Solarion: Error fetching solutions data:",
                error
            );

            this.solutionsData = null;
        }
    }

    // ---------------------------------------------------------
    // Render dynamic solution content
    // ---------------------------------------------------------

    start() {
        if (!this.solutionsData) {
            return;
        }

        const data = this.solutionsData;

        // Preserve the original target content for cleanup
        this.removeChildren(this.targetEl);

        this.renderAt(
            "theme_solarion.solutions_dynamic_content",
            {
                featured_product: data.featured_product,
                other_products: data.other_products,
            },
            this.targetEl,
            "beforeend"
        );
    }
}

// Register Solarion solutions interaction

registry.category("public.interactions").add(
    "theme_solarion.solarion_solutions",
    SolarionSolutionsWidget
);
