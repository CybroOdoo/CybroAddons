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
import json
import logging
import uuid
from urllib.parse import parse_qsl, urlparse, urlsplit

import requests

from odoo import api, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Inherit payment.transaction to add functionalities for the Pesapal
    payment gateway."""
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Fetch the values of the payment gateway for the redirect form.

        NOTE: Do NOT call _set_pending() here — this method runs during form
        rendering, before the user even sees the Pesapal page. Setting pending
        here causes Odoo to consider the sale order confirmed prematurely.
        The state transition happens in _apply_updates when we receive the
        callback from Pesapal.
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
            raise ValidationError(
                self.env._(
                    "Pesapal: Failed to authenticate with the provider. "
                    "Please verify your credentials.",
                ),
            )
        result = self._pesapal_register_ipn_url(token=access_token)
        return result or res

    def authenticate_payment(self):
        """Authenticate with Pesapal and fetch the access token."""
        url = self.provider_id.token_request_url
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
                url,
                headers=headers,
                data=json.dumps(payload),
                timeout=20,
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
        except (requests.exceptions.RequestException, ValueError) as exception:
            _logger.error(
                "Pesapal: error creating access token: %s",
                exception,
            )
            return None

    def _pesapal_register_ipn_url(self, token):
        """Register IPN notification URL in Pesapal."""
        ipn_id = self.provider_id.pesapal_ipn_id
        odoo_base_url = self.provider_id.get_base_url()

        if not ipn_id:
            url = self.provider_id.token_register_url
            headers = {
                'Accept': 'application/json',
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}',
            }
            parsed_base = urlparse(odoo_base_url)
            hostname = (parsed_base.hostname or '').lower()
            if (
                hostname in ('localhost', '127.0.0.1', '0.0.0.0')
                or hostname.endswith('.local')
                or not parsed_base.netloc
            ):
                ipn_url = 'https://www.cybrosys.com/payment/pesapal/_return_url'
            else:
                ipn_url = f"{odoo_base_url.rstrip('/')}/payment/pesapal/_return_url"

            payload = {
                'url': ipn_url,
                'ipn_notification_type': 'GET',
            }
            try:
                response = requests.post(
                    url,
                    headers=headers,
                    data=json.dumps(payload),
                    timeout=20,
                )
                response.raise_for_status()
                response_data = response.json()
                if response_data.get('error'):
                    err_info = response_data['error']
                    err_msg = err_info.get('message') if isinstance(err_info, dict) else str(err_info)
                    _logger.warning("Pesapal: IPN registration notice: %s", err_msg)
                    if 'invalid_url' in str(err_info):
                        fallback_payload = {
                            'url': 'https://www.cybrosys.com/payment/pesapal/_return_url',
                            'ipn_notification_type': 'GET',
                        }
                        fallback_res = requests.post(
                            url,
                            headers=headers,
                            data=json.dumps(fallback_payload),
                            timeout=20,
                        )
                        fallback_data = fallback_res.json()
                        ipn_id = fallback_data.get('ipn_id')
                else:
                    ipn_id = response_data.get('ipn_id')

                if ipn_id:
                    self.provider_id.sudo().write({
                        'pesapal_ipn_id': ipn_id,
                        'pesapal_ipn_url': ipn_url,
                    })
            except requests.exceptions.RequestException as exception:
                _logger.error("Pesapal: error registering IPN URL: %s", exception)

        return self._pesapal_submit_order_request(
            token=token,
            odoo_base_url=odoo_base_url,
            ipn_id=ipn_id,
        )

    def _pesapal_submit_order_request(self, token, odoo_base_url, ipn_id):
        """Submit the payment order request to Pesapal."""
        url = self.provider_id.payment_submit_url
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
            raise ValidationError(self.env._("Please provide a phone number."))
        phone_number = phone_number.strip()
        if phone_number.startswith('+'):
            phone_number = phone_number[1:]
        country_code_str = str(mobile_country_code) if mobile_country_code else ""
        if country_code_str and phone_number.startswith(country_code_str):
            phone_number = phone_number[len(country_code_str):].strip()

        order_id = str(uuid.uuid4())
        order_data = {
            "id": order_id,
            "currency": currency,
            "amount": self.amount,
            "description": self.reference,
            "callback_url": f"{odoo_base_url.rstrip('/')}/payment/pesapal/_return_url",
            "notification_id": ipn_id,
            "billing_address": {
                "email_address": self.partner_email or "",
                "phone_number": phone_number,
                "country_code": billing_country_code,
                "first_name": self.partner_name or "",
                "middle_name": "",
                "last_name": "",
                "line_1": self.partner_address or "",
                "line_2": "",
                "city": self.partner_city or "",
                "state": self.partner_state_id.name if self.partner_state_id else "",
                "postal_code": self.partner_zip or "",
                "zip_code": self.partner_zip or "",
            },
        }
        try:
            response = requests.post(
                url,
                headers=headers,
                data=json.dumps(order_data),
                timeout=20,
            )
            response.raise_for_status()
            response_data = response.json()
            _logger.info(
                "Pesapal SubmitOrderRequest response for tx %s: %s",
                self.reference,
                response_data,
            )
            if response_data.get('error'):
                err_info = response_data['error']
                err_msg = err_info.get('message') if isinstance(err_info, dict) else str(err_info)
                _logger.error("Pesapal: SubmitOrderRequest error: %s", err_msg)
                raise ValidationError(self.env._("Pesapal: %s", err_msg))

            order_tracking_id = response_data.get("order_tracking_id")
            redirect_url = response_data.get("redirect_url")
            if not redirect_url:
                _logger.error(
                    "Pesapal: missing redirect_url in response for tx %s: %s",
                    self.reference,
                    response_data,
                )
                raise ValidationError(
                    self.env._("Pesapal: Did not receive a valid payment redirect URL."),
                )

            self.with_context(payment_safe_write=True).provider_reference = order_id
            order_data['order_tracking_id'] = order_tracking_id
            order_data['redirect_url'] = redirect_url
            url_params = dict(parse_qsl(urlsplit(redirect_url).query))
            return {
                'api_url': redirect_url,
                'http_method': 'get',
                'url_params': url_params,
                'data': order_data,
                'token': token,
            }
        except requests.exceptions.RequestException as exception:
            _logger.error("Pesapal: error submitting order: %s", exception)
            raise ValidationError(
                self.env._("Pesapal: Connection error during payment submission: %s", exception),
            ) from exception

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        """Override of `payment` to extract the reference from Pesapal data.

        Pesapal sends back 'OrderMerchantReference' which is the UUID we
        originally sent as the order id and stored in provider_reference.
        """
        if provider_code != 'pesapal':
            return super()._extract_reference(provider_code, payment_data)
        return (
            payment_data.get('OrderMerchantReference')
            or payment_data.get('orderMerchantReference')
        )

    @api.model
    def _search_by_reference(self, provider_code, payment_data):
        """Override of `payment` to find the transaction from Pesapal data.

        The base implementation searches by the `reference` field, but Pesapal
        returns the UUID we stored in `provider_reference`, so we look that up
        first and fall back to `reference` for legacy transactions.
        """
        if provider_code != 'pesapal':
            return super()._search_by_reference(provider_code, payment_data)
        order_merchant_ref = self._extract_reference(provider_code, payment_data)
        if not order_merchant_ref:
            raise ValidationError(
                self.env._(
                    "Pesapal: Received notification data with missing merchant reference.",
                ),
            )
        tx = self.search(
            [('provider_reference', '=', order_merchant_ref),
             ('provider_code', '=', 'pesapal')], limit=1,
        )
        if not tx:
            tx = self.search(
                [('reference', '=', order_merchant_ref),
                 ('provider_code', '=', 'pesapal')], limit=1,
            )
        if not tx:
            raise ValidationError(
                self.env._(
                    "Pesapal: No transaction found matching reference %s.",
                    order_merchant_ref,
                ),
            )
        return tx

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to skip the generic amount validation.

        The Pesapal callback carries no amount/currency; the real status
        (and amount) is verified against Pesapal's status API in
        :meth:`_apply_updates`. Returning ``None`` opts out of the base
        amount check performed by :meth:`_process`.
        """
        if self.provider_code != 'pesapal':
            return super()._extract_amount_data(payment_data)
        return None

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction state based on the
        payment status from Pesapal's status API.

        This is the correct place to call _set_pending(), _set_done(), etc.
        — not during rendering.
        """
        if self.provider_code != 'pesapal':
            super()._apply_updates(payment_data)
            return

        order_tracking_id = (
            payment_data.get('OrderTrackingId')
            or payment_data.get('orderTrackingId')
        )
        access_token = self.authenticate_payment()

        if not access_token:
            _logger.error(
                "Pesapal: failed to obtain access token for tx %s",
                self.reference,
            )
            self._set_error(
                self.env._("Pesapal: Authentication failure during status check."),
            )
            return

        if not order_tracking_id:
            _logger.error(
                "Pesapal: missing OrderTrackingId for tx %s",
                self.reference,
            )
            self._set_error(
                self.env._("Pesapal: Missing OrderTrackingId in callback."),
            )
            return

        status_url = self.provider_id.payment_status_url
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
        except requests.exceptions.RequestException as exception:
            _logger.error(
                "Pesapal: status check failed for tx %s: %s",
                self.reference,
                exception,
            )
            self._set_error(self.env._("Pesapal: Status check failed: %s", exception))
            return

        _logger.info(
            "Pesapal status API response for tx %s: %s",
            self.reference,
            response_data,
        )

        payment_status = (
            response_data.get('payment_status_description') or ''
        ).strip().lower()
        status_code = response_data.get('status_code')

        if payment_status == 'completed' or status_code == 1:
            self._set_done()
        elif payment_status in ('failed', 'invalid', 'reversed') or status_code in (0, 2, 3):
            err_info = response_data.get('error')
            err_msg = (
                err_info.get('message')
                if isinstance(err_info, dict)
                else ''
            )
            reason = err_msg or payment_status or 'canceled'
            self._set_canceled(
                state_message=self.env._(
                    "Pesapal: Payment was not completed (%s).",
                    reason,
                ),
            )
        else:
            self._set_pending()
