#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
import ast
import logging
import pprint

from werkzeug.utils import redirect

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)


class PaymentPesapalController(http.Controller):
    """Controller for handling Pesapal payment callbacks."""

    @http.route('/payment/pesapal/response', type='http', auth='public',
                website=True, methods=['POST'], csrf=False, save_session=False)
    def pesapal_payment_response(self, **data):
        """Handle the payment redirect response from Pesapal."""
        try:
            payment_data = ast.literal_eval(data.get("data", "{}"))
        except (ValueError, SyntaxError):
            _logger.error(
                "Pesapal: invalid payment data received in response: %s",
                data,
            )
            return request.redirect('/payment/status')
        redirect_url = payment_data.get("redirect_url")
        if not redirect_url:
            _logger.error(
                "Pesapal: missing redirect_url in payment data: %s",
                payment_data,
            )
            return request.redirect('/payment/status')
        return redirect(redirect_url)

    @http.route('/payment/pesapal/_return_url', type='http', auth='public',
                website=True, methods=['GET', 'POST'], csrf=False, save_session=False)
    def pesapal_checkout(self, **data):
        """Handle Pesapal callback: both browser redirect and IPN notification.

        Pesapal sends OrderTrackingId, OrderMerchantReference, and
        OrderNotificationType as GET query parameters.
        """
        _logger.info("Received Pesapal return data:\n%s",
                     pprint.pformat(data))
        try:
            tx_sudo = (
                request.env['payment.transaction']
                .sudo()
                ._search_by_reference('pesapal', data)
            )
        except ValidationError:
            _logger.exception("Pesapal: unable to find transaction for data: %s", data)
            return request.redirect('/payment/status')
        if tx_sudo:
            tx_sudo._record(data)
        return request.redirect('/payment/status')

    @http.route('/payment/pesapal/failed', type='http', auth='public',
                website=True)
    def payment_failed(self):
        """Handle failed payment redirections."""
        return request.redirect('/payment/status')
