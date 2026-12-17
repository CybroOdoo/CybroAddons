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
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from werkzeug.urls import url_join

from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.addons.payment.logging import get_payment_logger

_logger = get_payment_logger(__name__, sensitive_keys={'token'})

BITPAY_DONE_STATUSES = ('paid', 'confirmed', 'complete')
BITPAY_CANCEL_STATUSES = ('expired', 'invalid')
BITPAY_PENDING_STATUSES = ('new',)


class PaymentTransaction(models.Model):
    """BitPay Payment Transaction Extension."""

    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Override of `payment` to create the BitPay invoice and return its rendering values.

        :param dict processing_values: Generic processing values.
        :return: BitPay rendering values dictionary.
        :rtype: dict
        :raise ValidationError: If BitPay does not return an invoice id.
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'bitpay':
            return res

        _logger.info("Creating BitPay invoice for transaction %s.", self.reference)
        base_url = self.provider_id.get_base_url()
        return_url = url_join(base_url, f'/payment/bitpay/return?ref={self.reference}')
        payload = {
            'token': self.provider_id.bitpay_pos_token,
            'price': self.amount,
            'currency': self.currency_id.name,
            'orderId': self.reference,
            'notificationURL': url_join(base_url, '/payment/bitpay/notification'),
            'redirectURL': return_url,
            'closeURL': return_url,
            'autoRedirect': True,
            'fullNotifications': True,
            'extendedNotifications': True,
            'transactionSpeed': 'medium',
        }
        if self.partner_email:
            payload['buyer'] = {'email': self.partner_email}

        response_data = self.provider_id._bitpay_make_request(
            'invoices', payload=payload, method='POST'
        )
        invoice_id = None
        if isinstance(response_data, dict):
            if isinstance(response_data.get('data'), dict):
                invoice_id = response_data['data'].get('id')
            invoice_id = invoice_id or response_data.get('id')
        if not invoice_id:
            _logger.error("BitPay returned no invoice id for transaction %s.", self.reference)
            raise ValidationError(_("Could not generate the BitPay invoice."))

        _logger.info("BitPay invoice %s created for %s.", invoice_id, self.reference)
        self.with_context(payment_safe_write=True).write({'provider_reference': invoice_id})
        res.update({
            'api_url': f"{self.provider_id._bitpay_get_api_url()}/invoice",
            'invoice_id': invoice_id,
        })
        return res

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        """Override of `payment` to extract the reference from BitPay data.

        The reference is the invoice 'orderId' (IPN payloads may nest it under 'data'), or the
        'ref' query parameter of the return URL.

        :param str provider_code: Provider code.
        :param dict payment_data: BitPay invoice, IPN or return data.
        :return: The transaction reference.
        :rtype: str
        """
        if provider_code != 'bitpay':
            return super()._extract_reference(provider_code, payment_data)

        for data in (payment_data.get('data'), payment_data):
            if isinstance(data, dict):
                reference = data.get('orderId') or data.get('ref') or data.get('reference')
                if reference:
                    return reference
        return None

    def _bitpay_fetch_verified_invoice(self):
        """Fetch the transaction's invoice from BitPay with the POS token.

        Incoming IPN and return data are never trusted: only the invoice fetched from BitPay is
        used to update the transaction.

        :return: The verified invoice data.
        :rtype: dict
        :raise ValidationError: If the invoice cannot be fetched or does not match the transaction.
        """
        self.ensure_one()
        if not self.provider_reference:
            raise ValidationError(
                _("No BitPay invoice is linked to transaction %s.", self.reference)
            )
        invoice_data = self.provider_id._bitpay_fetch_invoice(self.provider_reference)
        if (
            invoice_data.get('id') != self.provider_reference
            or invoice_data.get('orderId') != self.reference
        ):
            raise ValidationError(_(
                "The BitPay invoice does not match transaction %s.", self.reference
            ))
        return invoice_data

    def _bitpay_sync_live_invoice_status(self):
        """Fetch the invoice from BitPay and record it for processing.

        :return: Whether verified invoice data were recorded.
        :rtype: bool
        """
        self.ensure_one()
        if self.provider_code != 'bitpay' or not self.provider_id.bitpay_pos_token:
            return False

        try:
            invoice_data = self._bitpay_fetch_verified_invoice()
        except ValidationError as error:
            _logger.warning(
                "Unable to fetch the BitPay invoice of transaction %s: %s", self.reference, error
            )
            return False

        _logger.info(
            "Recording BitPay invoice %s with status '%s' for transaction %s.",
            invoice_data.get('id'), invoice_data.get('status'), self.reference,
        )
        self._record(invoice_data)
        return True

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to extract the amount and currency from the BitPay invoice.

        :param dict payment_data: The verified BitPay invoice data.
        :return: Amount data dictionary containing 'amount' and 'currency_code'.
        :rtype: dict
        """
        if self.provider_code != 'bitpay':
            return super()._extract_amount_data(payment_data)

        price = payment_data.get('price')
        return {
            'amount': float(price) if price is not None else None,
            'currency_code': payment_data.get('currency'),
        }

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction state from the BitPay invoice status.

        :param dict payment_data: The verified BitPay invoice data.
        """
        if self.provider_code != 'bitpay':
            super()._apply_updates(payment_data)
            return

        if payment_data.get('id'):
            self.provider_reference = payment_data['id']

        status = payment_data.get('status')
        _logger.info("Processing BitPay status '%s' for transaction %s.", status, self.reference)
        if status in BITPAY_DONE_STATUSES:
            self._set_done()
        elif status in BITPAY_CANCEL_STATUSES:
            self._set_canceled(_("BitPay invoice status: %s", status))
        elif status in BITPAY_PENDING_STATUSES:
            self._set_pending()
        else:
            _logger.warning(
                "Unhandled BitPay status '%s' for transaction %s.", status, self.reference
            )
