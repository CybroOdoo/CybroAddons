# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Safa KB(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    capture_manually = fields.Boolean(related='provider_id.capture_manually')

    # === ACTION METHODS ===#

    def action_credit_pay_set_done(self):
        """ Set the state of the credit_pay transaction to 'done'.

        :return: None
        """
        self.ensure_one()
        if self.provider_code != 'credit_pay':
            return
        payment_data = {'reference': self.reference, 'simulated_state': 'done'}
        self._process('credit_pay', payment_data)

    def action_credit_pay_set_canceled(self):
        """ Set the state of the credit_pay transaction to 'cancel'.

        :return: None
        """
        self.ensure_one()
        if self.provider_code != 'credit_pay':
            return

        payment_data = {'reference': self.reference, 'simulated_state': 'cancel'}
        self._process('credit_pay', payment_data)

    def action_credit_pay_set_error(self):
        """ Set the state of the credit_pay transaction to 'error'.

        :return: None
        """
        self.ensure_one()
        if self.provider_code != 'credit_pay':
            return

        payment_data = {'reference': self.reference, 'simulated_state': 'error'}
        self._process('credit_pay', payment_data)

    # === BUSINESS METHODS ===#

    def _send_payment_request(self):
        """Override of `payment` to simulate a payment request."""
        if self.provider_code != 'credit_pay':
            return super()._send_payment_request()

        simulated_state = self.token_id.demo_simulated_state
        payment_data = {'reference': self.reference, 'simulated_state': simulated_state}
        self._process('credit_pay', payment_data)

    def _send_refund_request(self):
        """Override of `payment` to simulate a refund."""
        if self.provider_code != 'credit_pay':
            return super()._send_refund_request()

        payment_data = {'reference': self.reference, 'simulated_state': 'done'}
        self._process('credit_pay', payment_data)

    def _send_capture_request(self):
        """Override of `payment` to simulate a capture request."""
        if self.provider_code != 'credit_pay':
            return super()._send_capture_request()

        payment_data = {
            'reference': self.reference,
            'simulated_state': 'done',
            'manual_capture': True,  # Distinguish manual captures from regular one-step captures.
        }
        self._process('credit_pay', payment_data)

    def _send_void_request(self):
        """Override of `payment` to simulate a void request."""
        if self.provider_code != 'credit_pay':
            return super()._send_void_request()

        payment_data = {'reference': self.reference, 'simulated_state': 'cancel'}
        self._process('credit_pay', payment_data)

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to skip the amount validation for credit payments."""
        if self.provider_code != 'credit_pay':
            return super()._extract_amount_data(payment_data)
        return None

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction based on the payment data."""
        if self.provider_code != 'credit_pay':
            return super()._apply_updates(payment_data)

        # Update the provider reference.
        self.provider_reference = f'credit_pay-{self.reference}'

        # Create the token.
        if self.tokenize:
            # The reasons why we immediately tokenize the transaction instead of in `payment` are:
            # - To save the simulated state and payment details on the token while we have them.
            # - To allow customers to create tokens whose transactions will always end up in the
            #   said simulated state.
            self._tokenize(payment_data)

        # Update the payment state.
        state = payment_data['simulated_state']
        if state == 'pending':
            self._set_pending()
        elif state == 'done':
            if self.capture_manually and not payment_data.get('manual_capture'):
                self._set_authorized()
            else:
                self._set_done()
                # Immediately post-process the transaction if it is a refund, as the post-processing
                # will not be triggered by a customer browsing the transaction from the portal.
                if self.operation == 'refund':
                    self.env.ref('payment.cron_post_process_payment_tx')._trigger()
        elif state == 'cancel':
            self._set_canceled()
        else:  # Simulate an error state.
            self._set_error(self.env._("You selected the following credit_pay payment status: %s", state))

    def _extract_token_values(self, payment_data):
        """Override of `payment` to extract the token values from the payment data."""
        if self.provider_code != 'credit_pay':
            return super()._extract_token_values(payment_data)

        # Do not tokenize the transaction twice as `_update_from_payment_data` already does.
        if self.state in ('done', 'authorized'):
            return {}

        state = payment_data['simulated_state']
        return {
            'payment_details': payment_data['payment_details'],
            'provider_ref': 'credit_pay',
            'demo_simulated_state': state,
        }
