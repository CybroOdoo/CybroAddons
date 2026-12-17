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
import requests

from odoo import _, fields, models
from odoo.exceptions import ValidationError
from odoo.addons.payment.logging import get_payment_logger

_logger = get_payment_logger(__name__, sensitive_keys={'token'})

BITPAY_TEST_URL = 'https://test.bitpay.com'
BITPAY_PRODUCTION_URL = 'https://bitpay.com'
BITPAY_API_VERSION = '2.0.0'

BITPAY_SUPPORTED_CURRENCIES = (
    'USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF', 'JPY',
)


class PaymentProvider(models.Model):
    """BitPay Payment Provider Extension."""

    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('bitpay', "BitPay")],
        ondelete={'bitpay': 'set default'},
    )
    bitpay_pos_token = fields.Char(
        string="BitPay POS Token",
        help="Token generated from the BitPay dashboard under Payment Tools > API Tokens, "
             "using the 'pos' facade.",
        groups='base.group_system',
    )

    def _bitpay_get_api_url(self):
        """Return the BitPay API Base URL based on the Provider State."""
        self.ensure_one()
        return BITPAY_PRODUCTION_URL if self.is_live else BITPAY_TEST_URL

    def _bitpay_make_request(self, endpoint, payload=None, method='POST', params=None):
        """Execute a request to the BitPay API.

        The POS token is only ever sent in the JSON payload or in the query string `params`; it is
        never part of a logged URL, and the payment logger redacts every 'token' key.

        :param str endpoint: The API endpoint, relative to the API base URL.
        :param dict payload: The JSON body of the request.
        :param str method: The HTTP method of the request.
        :param dict params: The query string parameters of the request.
        :return: The 'data' content of the response.
        :rtype: dict|list
        :raise ValidationError: If the request fails or the response is invalid.
        """
        self.ensure_one()

        if not self.bitpay_pos_token:
            raise ValidationError(_(
                "BitPay POS Token is missing. Please configure it in Provider settings."
            ))

        base_url = self._bitpay_get_api_url().rstrip('/')
        url = f"{base_url}/{endpoint.lstrip('/')}" if endpoint else base_url
        headers = {
            'Content-Type': 'application/json',
            'X-Accept-Version': BITPAY_API_VERSION,
        }

        _logger.info("Sending %s request to BitPay endpoint '%s'.", method, endpoint)
        _logger.debug("BitPay request payload: %s", payload)

        try:
            response = requests.request(
                method=method,
                url=url,
                json=payload,
                params=params,
                headers=headers,
                timeout=30,
            )
            _logger.info("BitPay HTTP status: %s", response.status_code)
            response.raise_for_status()
        except requests.exceptions.HTTPError as err:
            status_code = err.response.status_code if err.response is not None else 0
            response_text = err.response.text if err.response is not None else str(err)
            _logger.error(
                "BitPay HTTP error %s on endpoint '%s'. Response: %s",
                status_code, endpoint, response_text[:2000],
            )
            if status_code == 401:
                raise ValidationError(_(
                    "BitPay authentication failed (401 Unauthorized). "
                    "Verify your token and API environment."
                )) from err
            try:
                err_json = err.response.json()
                err_msg = err_json.get('error') or err_json.get('message') or response_text
            except (ValueError, AttributeError):
                err_msg = response_text or str(err)
            raise ValidationError(_("BitPay API Error: %s", err_msg)) from err
        except requests.exceptions.RequestException as err:
            _logger.exception("Unable to reach BitPay endpoint '%s'.", endpoint)
            raise ValidationError(_("BitPay communication error: %s", err)) from err

        try:
            response_data = response.json()
        except ValueError as err:
            _logger.error("BitPay returned invalid JSON: %s", response.text[:2000])
            raise ValidationError(_("BitPay returned an invalid JSON response.")) from err

        _logger.debug("BitPay response data: %s", response_data)
        if isinstance(response_data, dict) and response_data.get('error'):
            raise ValidationError(
                _("BitPay API returned an error: %s", response_data['error'])
            )
        return (
            response_data.get('data', response_data)
            if isinstance(response_data, dict)
            else response_data
        )

    def _bitpay_fetch_invoice(self, invoice_id):
        """Fetch an invoice from BitPay with the POS token.

        :param str invoice_id: The BitPay invoice id.
        :return: The invoice data as returned by BitPay.
        :rtype: dict
        :raise ValidationError: If the invoice cannot be fetched.
        """
        self.ensure_one()
        invoice_data = self._bitpay_make_request(
            f'invoices/{invoice_id}',
            method='GET',
            params={'token': self.bitpay_pos_token},
        )
        if not isinstance(invoice_data, dict):
            raise ValidationError(_("BitPay returned no data for invoice %s.", invoice_id))
        return invoice_data

    def _get_supported_currencies(self):
        """Restrict Supported Currencies to Accepted BitPay Fiat Price Currencies."""
        supported_currencies = super()._get_supported_currencies()
        if self.code == 'bitpay':
            supported_currencies = supported_currencies.filtered(
                lambda c: c.name in BITPAY_SUPPORTED_CURRENCIES
            )
        return supported_currencies

    def _get_default_payment_method_codes(self):
        """Return the Default Payment Method Codes for BitPay Provider."""
        self.ensure_one()
        if self.code != 'bitpay':
            return super()._get_default_payment_method_codes()
        return ['bitpay']

    def _get_redirect_form_view(self, is_validation=False):
        """Return BitPay Dedicated Redirect Form View."""
        self.ensure_one()
        if self.code != 'bitpay':
            return super()._get_redirect_form_view(is_validation=is_validation)
        return self.redirect_form_view_id or self.env.ref('bitpay_payment_gateway.redirect_form')
