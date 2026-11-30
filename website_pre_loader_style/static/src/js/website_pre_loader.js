/** @odoo-module **/
import { WebsitePreview } from '@website/client_actions/website_preview/website_preview';
import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { useState } from "@odoo/owl";

/**
 * Customization of BlockPreview setup method to handle the website preview style.
 */
patch(WebsitePreview.components.BlockPreview.prototype, {
    /**
     * Overrides the setup method to set the website preview style based on configuration.
     * @override
     */
    setup() {
        super.setup();
        this.spin_state = useState({
            enabled: true,
            style: 'dual',
        });
        rpc('/website_pre_loader_style/loader_config', {}).then((result) => {
            if (result) {
                this.spin_state.enabled = result.enabled;
                this.spin_state.style = result.loader_style || 'dual';
            }
        }).catch((error) => {
            // The loader still works with its defaults (enabled, 'dual'
            // style); only the configured style could not be loaded.
            console.warn("website_pre_loader_style: could not load the loader configuration, using defaults.", error);
        });
    },
});
