# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.addons.payment import utils as payment_utils


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    # === ACTION METHODS ===#

    def _credit_pay_process_action(self, simulated_state):
        """Process a simulated state transition directly for credit_pay transactions."""
        self.ensure_one()
        if self.provider_code != 'credit_pay':
            return
        payment_data = {
            'reference': self.reference,
            'simulated_state': simulated_state,
        }
        self.with_context(payment_safe_write=True)._process(payment_data)
        self._try_post_process()

    def action_credit_pay_set_done(self):
        """ Set the state of the credit_pay transaction to 'done'.

        Note: self.ensure_one()

        :return: None
        """
        self._credit_pay_process_action('done')

    def action_credit_pay_set_canceled(self):
        """ Set the state of the credit_pay transaction to 'cancel'.

        Note: self.ensure_one()

        :return: None
        """
        self._credit_pay_process_action('cancel')

    def action_credit_pay_set_error(self):
        """ Set the state of the credit_pay transaction to 'error'.

        Note: self.ensure_one()

        :return: None
        """
        self._credit_pay_process_action('error')

    # === BUSINESS METHODS ===#

    def _send_payment_request(self):
        """ Override of payment to simulate a payment request.

        Note: self.ensure_one()

        :return: None
        """
        if self.provider_code != 'credit_pay':
            return super()._send_payment_request()

        if not self.token_id:
            raise UserError(self.env._("The transaction is not linked to a token."))

        simulated_state = self.token_id.credit_pay_simulated_state
        payment_data = {
            'reference': self.reference,
            'simulated_state': simulated_state,
        }
        self._record(payment_data)

    def _send_refund_request(self):
        """ Override of payment to simulate a refund.

        Note: self.ensure_one()

        :return: None
        """
        if self.provider_code != 'credit_pay':
            return super()._send_refund_request()

        payment_data = {
            'reference': self.reference,
            'simulated_state': 'done',
        }
        self._record(payment_data)

    def _send_capture_request(self):
        """ Override of payment to simulate a capture request.

        Note: self.ensure_one()

        :return: None
        """
        if self.provider_code != 'credit_pay':
            return super()._send_capture_request()

        payment_data = {
            'reference': self.reference,
            'simulated_state': 'done',
            'manual_capture': True,
            # Distinguish manual captures from regular one-step captures.
        }
        self._record(payment_data)

    def _send_void_request(self):
        """ Override of payment to simulate a void request.

        Note: self.ensure_one()

        :return: None
        """
        if self.provider_code != 'credit_pay':
            return super()._send_void_request()

        payment_data = {
            'reference': self.reference,
            'simulated_state': 'cancel',
        }
        self._record(payment_data)

    def _get_specific_processing_values(self, processing_values):
        """Include a reference-bound access token for Credit Payment transactions."""
        values = super()._get_specific_processing_values(processing_values)
        if self.provider_code == 'credit_pay':
            values['credit_pay_access_token'] = payment_utils.generate_access_token(
                'credit_pay', self.reference, env=self.env,
            )
        return values

    def _post_process(self):
        """Create one approval request per fully settled website top-up order."""
        transactions = self.filtered(lambda tx: tx.state == 'done' and tx.operation != 'refund')
        product = self.env.ref('customer_credit_payment_website.credit_product_0')
        top_up_orders = transactions.sale_order_ids | transactions.source_transaction_id.sale_order_ids
        for order in top_up_orders.filtered('website_id'):
            lines = order.order_line.filtered(lambda line: line.product_id == product)
            if not lines or order.state == 'cancel':
                continue

            # Serialize settlement of multiple payments for the same top-up order.
            self.env.cr.execute(
                'UPDATE sale_order SET write_date = write_date WHERE id = %s', [order.id],
            )
            settled = order.transaction_ids.filtered(
                lambda tx: tx.state == 'done' and tx.provider_code != 'credit_pay'
            )
            settled_amount = 0
            for tx in settled:
                captures = tx.child_transaction_ids.filtered(
                    lambda child: child.operation == tx.operation and child.state in ('done', 'cancel')
                )
                settled_amount += (
                    sum(captures.filtered(lambda child: child.state == 'done').mapped('amount'))
                    if captures else tx.amount
                )
            if order.currency_id.compare_amounts(settled_amount, order.amount_total) < 0:
                continue

            CreditAmount = self.env['credit.amount'].sudo()
            if CreditAmount.search_count([('sale_order_id', '=', order.id)], limit=1):
                continue
            amount = min(sum(lines.mapped('price_subtotal')), order.amount_total)
            if order.currency_id.compare_amounts(amount, 0) > 0:
                CreditAmount.create({
                    'customer_id': order.partner_id.id,
                    'amount': amount,
                    'sale_order_id': order.id,
                })
        return super()._post_process()

    def _credit_pay_order(self):
        """Return the website orders linked to the source or current transaction."""
        source = self.source_transaction_id or self
        return source.sale_order_ids.filtered('website_id')

    def _credit_pay_insufficient_balance_message(self):
        """Return the translated error message for insufficient customer credit."""
        return self.env._("The customer's credit balance is insufficient.")

    def _process(self, payment_data):
        """Process the payment and route website balance errors to the credit error page."""
        super()._process(payment_data)
        if (
            self.provider_code == 'credit_pay'
            and self.sale_order_ids.website_id
            and self.state == 'error'
            and self.state_message == self._credit_pay_insufficient_balance_message()
        ):
            self.landing_route = '/shop/credit/insufficient'

    def _credit_pay_update_balance(self, *, authorize_only=False):
        """Check available credit and record captured payments or refunds."""
        source = self.source_transaction_id or self
        order = self._credit_pay_order()
        if len(order) != 1 or self.operation == 'validation':
            return True

        partner = order.partner_id.sudo()
        partner._lock_credit_balance()
        if (
            self.operation != 'refund'
            and not partner.allow_credit_amount
            and self.currency_id.compare_amounts(self.amount, partner.credit_amount) > 0
        ):
            self._set_error(self._credit_pay_insufficient_balance_message())
            return False

        if authorize_only:
            return True

        Debit = self.env['debit.detail.lines'].sudo()
        if self.operation == 'refund' and not Debit.search_count([
            ('payment_transaction_id', 'in', (source | source.child_transaction_ids).ids),
            ('debit_amount', '<', 0),
        ], limit=1):
            return True

        details = partner._get_credit_details()
        Debit.create({
            'debit_id': details.id,
            'customer_id': partner.id,
            'payment_transaction_id': self.id,
            'debit_amount': -self.amount,
            'previous_debit_amount': details.debit_amount,
            'updated_amount': details.debit_amount - self.amount,
            'approve_date': fields.Datetime.now(),
        })
        partner.invalidate_recordset(['credit_amount'])
        return True

    def _apply_updates(self, payment_data):
        """ Override of `payment` to update the transaction based on dummy data.

        Note: self.ensure_one()

        :param dict payment_data: The simulated payment data.
        :return: None
        """
        if self.provider_code != 'credit_pay':
            return super()._apply_updates(payment_data)

        if self.state in ('done', 'cancel') or not self.provider_id.active:
            return
        self.provider_reference = f'credit_pay-{self.reference}'

        if self.tokenize:
            self._tokenize(payment_data)

        state = payment_data['simulated_state']
        if state == 'pending':
            self._set_pending()
        elif state == 'done':
            order = self._credit_pay_order()
            product = self.env.ref('customer_credit_payment_website.credit_product_0')
            if product in order.order_line.product_id:
                self._set_error(self.env._("Use another payment method to add credit."))
                return
            if (
                self.capture_manually
                and not payment_data.get('manual_capture')
                and self.operation != 'refund'
            ):
                if self._credit_pay_update_balance(authorize_only=True):
                    self._set_authorized()
            elif self._credit_pay_update_balance():
                self._set_done()
        elif state == 'cancel':
            self._set_canceled()
        else:  # Simulate an error state.
            self._set_error(
                self.env._("You selected the following credit payment status: %s", state)
            )

    def _extract_amount_data(self, payment_data):
        """ Override of `payment` to skip amount validation for credit_pay flows. """
        if self.provider_code != 'credit_pay':
            return super()._extract_amount_data(payment_data)
        return None

    def _extract_token_values(self, payment_data):
        """ Override of `payment` to extract token values from simulated payment data. """
        if self.provider_code != 'credit_pay':
            return super()._extract_token_values(payment_data)

        if self.state in ('done', 'authorized'):
            return {}

        return {
            'payment_details': payment_data.get('payment_details'),
            'provider_ref': 'fake provider reference',
            'credit_pay_simulated_state': payment_data.get('simulated_state'),
        }
