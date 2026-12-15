import { _t } from '@web/core/l10n/translation';
import { rpc, RPCError } from '@web/core/network/rpc';
import { patch } from '@web/core/utils/patch';

import { PaymentForm } from '@payment/interactions/payment_form';

patch(PaymentForm.prototype, {
    /**
     * Prepare the inline form of Credit Pay for direct payment.
     *
     * @override method from @payment/interactions/payment_form
     * @private
     * @param {number} providerId - The id of the selected payment option's provider.
     * @param {string} providerCode - The code of the selected payment option's provider.
     * @param {number} paymentOptionId - The id of the selected payment option.
     * @param {string} paymentMethodCode - The code of the selected payment method, if any.
     * @param {string} flow - The online payment flow of the selected payment option.
     * @return {void}
     */
    async _prepareInlineForm(providerId, providerCode, paymentOptionId, paymentMethodCode, flow) {
        if (providerCode !== 'credit_pay') {
            await super._prepareInlineForm(...arguments);
            return;
        } else if (flow === 'token') {
            return;
        }
        this._setPaymentFlow('direct');
    },

    /**
     * Simulate a feedback from the credit_pay provider and redirect to the status page.
     *
     * @override method from @payment/interactions/payment_form
     * @private
     * @param {string} providerCode - The code of the selected payment option's provider.
     * @param {number} paymentOptionId - The id of the selected payment option.
     * @param {string} paymentMethodCode - The code of the selected payment method, if any.
     * @param {object} processingValues - The processing values of the transaction.
     * @return {void}
     */
    async _processDirectFlow(providerCode, paymentOptionId, paymentMethodCode, processingValues) {
        if (providerCode !== 'credit_pay') {
            await super._processDirectFlow(...arguments);
            return;
        }
        const customerInput = document.querySelector('[name=credit_pay_payment_details]')?.value || '';
        const simulatedPaymentState =
            document.getElementById('credit_pay_simulated_state')?.value || 'done';
        return rpc('/payment/credit_pay/simulate_payment', {
            reference: processingValues.reference,
            access_token: processingValues.credit_pay_access_token,
            payment_details: customerInput,
            simulated_state: simulatedPaymentState,
        }).then(() => {
            window.location = '/payment/status';
        }).catch((error) => {
            if (error instanceof RPCError) {
                this._displayErrorDialog(_t('Payment processing failed'), error.data.message);
                this._enableButton();
            } else {
                return Promise.reject(error);
            }
        });
    },
});
