/** @odoo-module **/
import { BlockUI } from "@web/core/ui/block_ui";
import { patch } from "@web/core/utils/patch";
import { useState } from "@odoo/owl";

/**
 * Customization of BlockUI setup method to handle the loading spinner and style.
 */
patch(BlockUI.prototype, {
    /**
     * Custom setup method.
     */
    setup() {
        super.setup(...arguments);
        this.spin_state = useState({
            enabled: true,
            loader_style: "dual",
        });
        fetch("/website_pre_loader_style/loader_config")
            .then((response) => (response.ok ? response.json() : null))
            .then((result) => {
                if (result) {
                    this.spin_state.enabled = Boolean(result.enabled);
                    this.spin_state.loader_style = result.loader_style || "dual";
                }
            })
            .catch(() => {});
    },
});
