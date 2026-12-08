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
import json
import logging
import uuid

import requests

from odoo import _, api, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Inherits payment.transaction to add Pesapal payment gateway support."""
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Fetch the values of the payment gateway for the redirect form.

        NOTE: Do NOT call _set_pending() here — this method runs during form
        rendering, before the user sees the Pesapal page. The state transition
        happens in _apply_updates when we receive the callback from Pesapal.
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'pesapal':
            return res
        access_token = self.authenticate_payment()
        if not access_token:
            _logger.error(
                "Pesapal: failed to obtain access token for tx %s",
                self.reference,
            )
            raise ValidationError(_(
                "Pesapal: Failed to authenticate with the provider. "
                "Please verify your credentials."
            ))
        result = self._pesapal_register_ipn_url(token=access_token)
        return result or res

    def authenticate_payment(self):
        """Fetch the Pesapal OAuth access token."""
        url = self.provider_id._pesapal_get_api_url('token_request_url')
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
        }
        payload = {
            'consumer_key': self.provider_id.pesapal_consumer_key,
            'consumer_secret': self.provider_id.pesapal_consumer_secret,
        }
        try:
            response = requests.post(
                url, headers=headers, data=json.dumps(payload), timeout=20
            )
            response.raise_for_status()
            response_data = response.json()
            token = response_data.get('token')
            if not token:
                _logger.error(
                    "Pesapal: response did not contain 'token': %s",
                    response_data,
                )
            return token
        except (requests.exceptions.RequestException, ValueError) as exc:
            _logger.error("Pesapal: error creating access token: %s", exc)
            return None

    def _pesapal_register_ipn_url(self, token):
        """Register IPN URL in Pesapal and submit the order request."""
        url = self.provider_id._pesapal_get_api_url('token_register_url')
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token}',
        }
        odoo_base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url'
        )
        ipn_url = f"{odoo_base_url}/payment/pesapal/_return_url"
        payload = {
            'url': ipn_url,
            'ipn_notification_type': 'GET',
        }
        try:
            response = requests.post(
                url, headers=headers, data=json.dumps(payload), timeout=20
            )
            response.raise_for_status()
            response_data = response.json()
            ipn_id = response_data.get('ipn_id')
            return self._pesapal_submit_order_request(
                token=token,
                odoo_base_url=odoo_base_url,
                ipn_id=ipn_id,
            )
        except requests.exceptions.RequestException as exc:
            _logger.error("Pesapal: error registering IPN URL: %s", exc)
            return None

    def _pesapal_submit_order_request(self, token, odoo_base_url, ipn_id):
        """Submit the payment order request to Pesapal."""
        url = self.provider_id._pesapal_get_api_url('payment_submit_url')
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token}',
        }
        currency = self.currency_id.name
        mobile_country_code = self.partner_id.country_id.phone_code
        billing_country_code = self.partner_id.country_id.code or ""
        phone_number = self.partner_phone
        if not phone_number:
            raise ValidationError(_("Please provide the phone number."))
        phone_number = phone_number.strip()
        if phone_number.startswith('+'):
            phone_number = phone_number[1:].strip()
        country_code_str = str(mobile_country_code) if mobile_country_code else ''
        if country_code_str and phone_number.startswith(country_code_str):
            phone_number = phone_number[len(country_code_str):].strip()

        order_id = str(uuid.uuid4())
        state_name = (
            self.partner_state_id.name if self.partner_state_id else ""
        )
        order_data = {
            "id": order_id,
            "currency": currency,
            "amount": self.amount,
            "description": self.reference,
            "callback_url": f"{odoo_base_url}/payment/pesapal/_return_url",
            "notification_id": ipn_id,
            "billing_address": {
                "email_address": self.partner_email,
                "phone_number": phone_number,
                "country_code": billing_country_code,
                "first_name": self.partner_name,
                "middle_name": "",
                "last_name": "",
                "line_1": self.partner_address,
                "line_2": "",
                "city": self.partner_city,
                "state": state_name,
                "postal_code": self.partner_zip or "",
                "zip_code": self.partner_zip or "",
            },
        }
        try:
            response = requests.post(
                url, headers=headers, data=json.dumps(order_data), timeout=10
            )
            response.raise_for_status()
            response_data = response.json()
            _logger.info(
                "Pesapal SubmitOrderRequest response for tx %s: %s",
                self.reference,
                response_data,
            )
            self.provider_reference = order_id
            order_data['order_tracking_id'] = response_data.get(
                'order_tracking_id'
            )
            order_data['redirect_url'] = response_data.get('redirect_url')
            return {
                'api_url': f"{odoo_base_url}/payment/pesapal/response",
                'data': order_data,
                'token': token,
            }
        except requests.exceptions.RequestException as exc:
            _logger.error("Pesapal: error submitting order: %s", exc)
            return None

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        """Extract the merchant reference from Pesapal callback data."""
        if provider_code != 'pesapal':
            return super()._extract_reference(provider_code, payment_data)
        return payment_data.get('OrderMerchantReference')

    @api.model
    def _search_by_reference(self, provider_code, payment_data):
        """Find the transaction matching the Pesapal merchant reference."""
        if provider_code != 'pesapal':
            return super()._search_by_reference(provider_code, payment_data)
        order_merchant_ref = self._extract_reference(
            provider_code, payment_data
        )
        if not order_merchant_ref:
            raise ValidationError(_(
                "Pesapal: Received notification data with missing "
                "merchant reference."
            ))
        tx = self.search([
            ('provider_reference', '=', order_merchant_ref),
            ('provider_code', '=', 'pesapal'),
        ], limit=1)
        if not tx:
            tx = self.search([
                ('reference', '=', order_merchant_ref),
                ('provider_code', '=', 'pesapal'),
            ], limit=1)
        if not tx:
            raise ValidationError(_(
                "Pesapal: No transaction found matching reference %s.",
                order_merchant_ref,
            ))
        return tx

    def _extract_amount_data(self, payment_data):
        """Skip generic amount check; status is verified via Pesapal API."""
        if self.provider_code != 'pesapal':
            return super()._extract_amount_data(payment_data)
        return None

    def _apply_updates(self, payment_data):
        """Update transaction state from Pesapal's transaction status API."""
        if self.provider_code != 'pesapal':
            return super()._apply_updates(payment_data)

        order_tracking_id = payment_data.get('OrderTrackingId')
        access_token = self.authenticate_payment()

        if not access_token:
            _logger.error(
                "Pesapal: failed to obtain access token for tx %s",
                self.reference,
            )
            self._set_error(
                _("Pesapal: authentication failure during status check.")
            )
            return

        if not order_tracking_id:
            _logger.error(
                "Pesapal: missing OrderTrackingId for tx %s",
                self.reference,
            )
            self._set_error(
                _("Pesapal: missing OrderTrackingId in callback.")
            )
            return

        status_url = self.provider_id._pesapal_get_api_url('payment_status_url')
        url = f"{status_url}{order_tracking_id}"
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {access_token}',
        }
        try:
            response = requests.get(url, headers=headers, timeout=20)
            response.raise_for_status()
            response_data = response.json()
        except requests.exceptions.RequestException as exc:
            _logger.error(
                "Pesapal: status check failed for tx %s: %s",
                self.reference,
                exc,
            )
            self._set_error(
                _("Pesapal: status check failed — %s", exc)
            )
            return

        _logger.info(
            "Pesapal status API response for tx %s: %s",
            self.reference,
            response_data,
        )

        payment_status = response_data.get('payment_status_description', '')
        if payment_status == 'Completed':
            self._set_done()
        elif payment_status in ('Failed', 'Invalid', 'Reversed'):
            self._set_canceled()
        else:
            self._set_pending()
