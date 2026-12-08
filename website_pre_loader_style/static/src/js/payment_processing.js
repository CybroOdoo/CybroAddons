/** @odoo-module **/
/**
 * Payment Post-Processing Interaction patch (Odoo 19).
 * Patches the core PaymentPostProcessing Interaction to block the UI while
 * the payment is being processed.
 */
import { PaymentPostProcessing } from "@payment/interactions/post_processing";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(PaymentPostProcessing.prototype, {
    /**
     * Override start() to display a blocking UI overlay before polling begins.
     */
    async start() {
        if (this.services && this.services.ui) {
            this.services.ui.block({
                message: _t("We are processing your payment, please wait ..."),
            });
        }
        return super.start(...arguments);
    },
});
