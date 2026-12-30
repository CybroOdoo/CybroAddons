import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { patch } from "@web/core/utils/patch";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { _t } from "@web/core/l10n/translation";

patch(PosStore.prototype, {
    getValidationOrderOptions(args = {}) {
        const opts = super.getValidationOrderOptions(...arguments);
        const { order = this.getOrder() } = args;
        if (order?.is_partial_payment && !order.payment_ids?.length) {
            delete opts.fastPaymentMethod;
        }
        return opts;
    },
});

patch(PaymentScreen.prototype, {
    // Toggle Partial Payment flag and enable/disable related UI
    PartialPaymentButton() {
        if (!this.currentOrder.getPartner()) {
            this.dialog.add(AlertDialog, {
                title: _t("No partner selected"),
                body: _t("Please select a partner."),
            });
            return false;
        }

        if (this.currentOrder.getPartner()?.prevent_partial_payment) {
            this.dialog.add(AlertDialog, {
                title: _t("Partial Payment Not Allowed"),
                body: _t("The customer is not allowed to make partial payments."),
            });
            return false;
        }

        if (this.pos.currency.isZero(this.currentOrder.remainingDue)) {
            this.dialog.add(AlertDialog, {
                title: _t("Cannot Validate This Order"),
                body: _t("The amount is fully paid. Disable Partial Payment to validate this order."),
            });
            return false;
        }

        this.currentOrder.is_partial_payment = !this.currentOrder.is_partial_payment;
    },
});

// Override validateOrder to handle partial payment validation logic
patch(OrderPaymentValidation.prototype, {
    async validateOrder(isForceValidate) {
        if (!this.order.is_partial_payment) {
            // Normal flow
            return await super.validateOrder(...arguments);
        }

        if ((await this.askBeforeValidation()) === false) {
            return false;
        }

        this.pos.numberBuffer.capture();

        if (!this.checkCashRoundingHasBeenWellApplied()) {
            return false;
        }

        if (this.order.isRefundInProcess()) {
            return false;
        }

        // If full amount has since been paid, fall back to standard validation
        if (this.pos.currency.isZero(this.order.remainingDue) && this.order.payment_ids.length > 0) {
            this.order.is_partial_payment = false;
            return await super.validateOrder(...arguments);
        }

        if (this.order.getOrderlines().length === 0) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Empty Order"),
                body: _t("There must be at least one product in your order before it can be validated and invoiced."),
            });
            return false;
        }

        if (!this.order.getPartner()) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("No partner selected"),
                body: _t("Please select a partner."),
            });
            return false;
        }

        // Partial payment validations
        if (this.order.getPartner()?.prevent_partial_payment) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Partial Payment Not Allowed"),
                body: _t("The customer is not allowed to make partial payments."),
            });
            return false;
        }

        if (!this.order.to_invoice) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Cannot Validate This Order"),
                body: _t("You need to enable Invoice to validate partial payments."),
            });
            return false;
        }

        if (!this.order.presetRequirementsFilled) {
            const { field, message } = this.order.uiState.requiredPartnerDetails || {};
            this.pos.dialog.add(AlertDialog, {
                title: field ? _t("%s required", field) : _t("Missing required"),
                body: message || _t("Some required information is missing."),
            });
            return false;
        }

        // Remove incomplete or 0 payment lines before final validation
        const toRemove = [];
        for (const line of this.paymentLines) {
            if (!line.isDone() || line.amount === 0) {
                toRemove.push(line);
            }
        }
        for (const line of toRemove) {
            this.order.removePaymentline(line);
        }

        this.order.is_partial_payment = true;
        await this.shouldHideValidationBehindFeedbackScreen();
        return true;
    },
});
 