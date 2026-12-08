# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import ast
import logging
import pprint

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class PaymentPesapalController(http.Controller):
    """Controller for Pesapal payment gateway redirects and callbacks."""

    @http.route(
        '/payment/pesapal/response',
        type='http',
        auth='public',
        website=True,
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def pesapal_payment_response(self, **data):
        """Redirect the user to Pesapal's checkout URL from the form POST."""
        raw_data = data.get('data')
        if not raw_data:
            _logger.error("Pesapal: missing 'data' in response payload.")
            return request.redirect('/payment/status')
        try:
            payment_data = ast.literal_eval(raw_data)
        except (ValueError, SyntaxError, TypeError) as exc:
            _logger.error("Pesapal: malformed payment data: %s", exc)
            return request.redirect('/payment/status')
        if not isinstance(payment_data, dict):
            _logger.error(
                "Pesapal: unexpected payment data type: %s",
                type(payment_data).__name__,
            )
            return request.redirect('/payment/status')
        redirect_url = payment_data.get('redirect_url')
        if not redirect_url:
            _logger.error(
                "Pesapal: missing redirect_url in payment data: %s",
                payment_data,
            )
            return request.redirect('/payment/status')
        return request.redirect(redirect_url, local=False)

    @http.route(
        '/payment/pesapal/_return_url',
        type='http',
        auth='public',
        website=True,
        methods=['GET'],
        csrf=False,
        save_session=False,
    )
    def pesapal_checkout(self, **data):
        """Handle Pesapal callback: both browser redirect and IPN notification.

        Pesapal sends OrderTrackingId, OrderMerchantReference, and
        OrderNotificationType as GET query parameters.
        """
        _logger.info(
            "Received Pesapal return data:\n%s", pprint.pformat(data)
        )
        request.env['payment.transaction'].sudo()._process('pesapal', data)
        return request.redirect('/payment/status')
