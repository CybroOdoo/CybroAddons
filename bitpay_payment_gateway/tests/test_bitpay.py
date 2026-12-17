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
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway import BitPayController
from odoo.addons.bitpay_payment_gateway.tests.common import BitPayCommon

FETCH_INVOICE = (
    'odoo.addons.bitpay_payment_gateway.models.payment_provider.'
    'PaymentProvider._bitpay_fetch_invoice'
)


@tagged('post_install', '-at_install', 'bitpay_payment_gateway')
class BitPayTest(BitPayCommon, PaymentHttpCommon):
    """BitPay Controller Test Cases."""

    def _post_ipn(self, payload):
        """Post a JSON IPN payload to the notification route."""
        return self.url_open(
            self._build_url(BitPayController._notification_url),
            data=json.dumps(payload),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_ipn_confirms_transaction_with_verified_invoice(self):
        """The IPN triggers a fetch of the invoice; the fetched data confirm the transaction."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=self.invoice_data) as mock_fetch:
            response = self._post_ipn(self.notification_data)
        self.assertEqual(response.status_code, 200)
        mock_fetch.assert_called_once_with(self.invoice_id)
        self._run_processing()
        self.assertEqual(tx.state, 'done')

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_forged_ipn_does_not_confirm_transaction(self):
        """A forged 'complete' IPN is ignored when BitPay reports the invoice as unpaid."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=dict(self.invoice_data, status='new')):
            self._post_ipn({'orderId': tx.reference, 'status': 'complete'})
        self._run_processing()
        self.assertEqual(tx.state, 'pending')

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_ipn_with_foreign_invoice_is_ignored(self):
        """An IPN naming another invoice than the transaction's is ignored."""
        tx = self._create_bitpay_transaction()
        payload = dict(self.notification_data, data=dict(self.invoice_data, id='OtherInvoice'))
        with patch(FETCH_INVOICE) as mock_fetch:
            response = self._post_ipn(payload)
        self.assertEqual(response.status_code, 200)
        mock_fetch.assert_not_called()
        self.assertFalse(tx.payment_data_ids)

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_ipn_is_rejected_when_invoice_unavailable(self):
        """BitPay gets an error (and retries) when the invoice cannot be fetched."""
        self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, side_effect=ValidationError("Service Unavailable")):
            response = self._post_ipn(self.notification_data)
        self.assertEqual(response.status_code, 503)

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_ipn_amount_mismatch_sets_error(self):
        """A verified invoice with another amount puts the transaction in error."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=dict(self.invoice_data, price=1.0)):
            self._post_ipn(self.notification_data)
        self._run_processing()
        self.assertEqual(tx.state, 'error')

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_return_route_records_verified_invoice(self):
        """The customer return fetches the invoice and redirects to the status page."""
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=self.invoice_data):
            response = self._make_http_get_request(
                self._build_url(BitPayController._return_url), params={'ref': tx.reference}
            )
        self.assertTrue(response.url.endswith('/payment/status'))
        self.assertTrue(tx.payment_data_ids)

    @mute_logger(
        'odoo.addons.bitpay_payment_gateway.controllers.bitpay_payment_gateway',
        'odoo.addons.bitpay_payment_gateway.models.payment_transaction',
    )
    def test_return_route_redirects_when_invoice_unavailable(self):
        """The customer is still redirected when BitPay cannot be reached."""
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, side_effect=ValidationError("Service Unavailable")):
            response = self._make_http_get_request(
                self._build_url(BitPayController._return_url), params={'ref': tx.reference}
            )
        self.assertTrue(response.url.endswith('/payment/status'))
        self.assertFalse(tx.payment_data_ids)
