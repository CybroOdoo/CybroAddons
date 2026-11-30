/** @odoo-module **/
import { BlockUI } from "@web/core/ui/block_ui";
import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { useState, xml } from "@odoo/owl";

/**
 * Customization of BlockUI to display the configured pre-loader style.
 * In Odoo 18.0, BlockUI uses an inline `static template = xml`...`` without
 * a named QWeb template (web.BlockUI was only introduced in 19.0).
 * We patch BlockUI's static template to support custom loading styles,
 * and patch setup() to load the configuration from the backend.
 */
patch(BlockUI, {
    template: xml`
        <t t-if="this.state.blockState === this.BLOCK_STATES.UNBLOCKED">
            <div/>
        </t>
        <t t-else="">
            <t t-set="visiblyBlocked" t-value="this.state.blockState === this.BLOCK_STATES.VISIBLY_BLOCKED"/>
            <div class="o_blockUI fixed-top d-flex justify-content-center align-items-center flex-column vh-100"
                    t-att-class="visiblyBlocked ? '' : 'o_blockUI_invisible'">
                <t t-if="visiblyBlocked">
                    <div class="o_spinner mb-4">
                        <t t-if="this.spin_state and this.spin_state.enabled and this.spin_state.loader_style">
                            <img t-attf-src="/website_pre_loader_style/static/src/img/{{this.spin_state.loader_style}}.png" alt="Loading..."/>
                        </t>
                        <t t-else="">
                            <img src="/web/static/img/spin.svg" alt="Loading..."/>
                        </t>
                    </div>
                    <div class="o_message text-center px-4">
                        <t t-out="this.state.line1"/><br/>
                        <t t-out="this.state.line2"/>
                    </div>
                </t>
            </div>
        </t>
    `,
});

patch(BlockUI.prototype, {
    setup() {
        super.setup();
        this.spin_state = useState({
            enabled: true,
            loader_style: 'dual',
        });
        rpc('/website_pre_loader_style/loader_config', {}).then((result) => {
            if (result) {
                this.spin_state.enabled = result.enabled;
                this.spin_state.loader_style = result.loader_style || 'dual';
            }
        }).catch((error) => {
            console.warn("website_pre_loader_style: could not load loader configuration, using defaults.", error);
        });
    },
});
