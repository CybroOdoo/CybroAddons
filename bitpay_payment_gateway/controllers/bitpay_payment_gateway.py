# -*- coding: utf-8 -*-
###############################################################################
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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import json

from werkzeug.exceptions import ServiceUnavailable

from odoo import http
from odoo.http import request
from odoo.addons.payment.controllers.payment_status import PaymentStatus
from odoo.addons.payment.logging import get_payment_logger

_logger = get_payment_logger(__name__, sensitive_keys={'token'})


class BitPayController(http.Controller):
    """BitPay Controller for IPN Notifications and Return URLs."""

    _notification_url = '/payment/bitpay/notification'
    _return_url = '/payment/bitpay/return'

    @http.route(
        _return_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False,
        save_session=False,
    )
    def bitpay_return(self, **data):
        """Process the customer return from BitPay checkout and redirect to the status page.

        The return data only identify the transaction; its status is fetched from BitPay.

        :param dict data: Return parameters (the transaction reference as 'ref').
        :return: HTTP response redirecting to /payment/status.
        """
        _logger.info("Customer returned from BitPay checkout with data: %s", data)
        tx_sudo = request.env['payment.transaction'].sudo()._search_by_reference('bitpay', data)
        if tx_sudo and tx_sudo.state in ('draft', 'pending'):
            tx_sudo._bitpay_sync_live_invoice_status()
        return request.redirect('/payment/status')

    @http.route(_notification_url, type='http', auth='public', methods=['POST'], csrf=False)
    def bitpay_notification(self, **data):
        """Process a BitPay IPN (Instant Payment Notification).

        The IPN is not signed, so it is only used as a trigger: the invoice is fetched again from
        BitPay with the POS token and only that verified data is recorded on the transaction.

        :param dict data: Notification data passed as form data.
        :return: An empty string to acknowledge the notification.
        :raise ServiceUnavailable: If the invoice cannot be fetched from BitPay, so it retries.
        """
        raw_body = request.httprequest.get_data(as_text=True)
        try:
            notification_data = json.loads(raw_body) if raw_body else data
        except json.JSONDecodeError:
            notification_data = data
        if not isinstance(notification_data, dict):
            return ''
        _logger.info("BitPay IPN received with data: %s", notification_data)

        tx_sudo = request.env['payment.transaction'].sudo()._search_by_reference(
            'bitpay', notification_data
        )
        if not tx_sudo:
            return ''

        invoice_data = notification_data.get('data', notification_data)
        invoice_id = invoice_data.get('id') if isinstance(invoice_data, dict) else None
        if invoice_id and invoice_id != tx_sudo.provider_reference:
            _logger.warning(
                "BitPay IPN invoice %s does not match transaction %s.",
                invoice_id, tx_sudo.reference,
            )
            return ''

        if not tx_sudo._bitpay_sync_live_invoice_status():
            raise ServiceUnavailable()
        return ''


class BitPayPaymentStatus(PaymentStatus):
    """Extension of the Payment Status Controller to Sync the Live BitPay Status."""

    @http.route()
    def display_status(self, **kwargs):
        """Sync the live BitPay invoice status before rendering the payment status page.

        :param dict kwargs: Request keyword arguments.
        :return: Rendered status page response.
        """
        monitored_tx = self._get_monitored_transaction()
        if (
            monitored_tx
            and monitored_tx.provider_code == 'bitpay'
            and monitored_tx.state in ('draft', 'pending')
            and not monitored_tx.payment_data_ids
        ):
            monitored_tx._bitpay_sync_live_invoice_status()
        return super().display_status(**kwargs)
