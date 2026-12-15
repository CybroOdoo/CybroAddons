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

from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError
from odoo.addons.payment import utils as payment_utils


class CreditDetails(http.Controller):
    """ Controllers to get the credit details and the credit amount of each
    partner."""

    @http.route('/credit/details', type='http', auth='user', website=True, methods=['GET'])
    def credit_details(self, **post):
        """ Get the credit amount for each user and return the credit payment
        page."""
        credit_amount = request.env.user.partner_id.sudo().credit_amount
        return request.render(
            'customer_credit_payment_website.credit_payment_page',
            {'credit_amount': credit_amount})

    @http.route('/add/credit/balance', type='http', auth='user', website=True, methods=['GET'])
    def add_credit_balance(self, **post):
        """ Add the credit amount from the website."""
        return request.render(
            'customer_credit_payment_website.add_credit_payment_page')


class PaymentCreditPayController(http.Controller):
    @http.route('/payment/credit_pay/simulate_payment', type='jsonrpc', auth='public')
    def credit_pay_simulate_payment(self, reference, access_token, simulated_state, **data):
        """Validate the access token and record the selected simulated payment result."""
        if not payment_utils.check_access_token(access_token, 'credit_pay', reference):
            raise ValidationError(request.env._("Invalid payment token."))

        tx = request.env['payment.transaction'].sudo()._search_by_reference(
            'credit_pay', {'reference': reference},
        )
        if (
            not tx
            or not tx.provider_id.active
            or tx.provider_id.is_live
            or tx.operation not in ('online_direct', 'validation')
            or tx.state != 'draft'
        ):
            raise ValidationError(request.env._("This credit payment is unavailable."))
        if simulated_state not in ('done', 'pending', 'cancel', 'error'):
            raise ValidationError(request.env._("Invalid payment status."))
        tx._record({
            'reference': reference,
            'simulated_state': simulated_state,
            'payment_details': data.get('payment_details') or 'Credit Payment',
        })
