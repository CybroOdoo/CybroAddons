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
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.bitpay_payment_gateway.tests.common import BitPayCommon

MAKE_REQUEST = (
    'odoo.addons.bitpay_payment_gateway.models.payment_provider.'
    'PaymentProvider._bitpay_make_request'
)
FETCH_INVOICE = (
    'odoo.addons.bitpay_payment_gateway.models.payment_provider.'
    'PaymentProvider._bitpay_fetch_invoice'
)


@tagged('post_install', '-at_install', 'bitpay_payment_gateway')
class TestBitPayPaymentTransaction(BitPayCommon):
    """Test Cases for BitPay Payment Transaction."""

    # === Invoice creation === #

    def test_invoice_creation(self):
        """Test successful BitPay invoice creation and rendering values."""
        tx = self._create_transaction('redirect')
        with patch(MAKE_REQUEST, return_value={'id': 'invoice_123'}) as mock_request:
            values = tx._get_specific_rendering_values({})

        self.assertEqual(tx.provider_reference, 'invoice_123')
        self.assertEqual(values['api_url'], 'https://test.bitpay.com/invoice')
        self.assertEqual(values['invoice_id'], 'invoice_123')
        payload = mock_request.call_args.kwargs['payload']
        self.assertEqual(payload['token'], self.provider.bitpay_pos_token)
        self.assertEqual(payload['price'], tx.amount)
        self.assertEqual(payload['currency'], 'USD')
        self.assertEqual(payload['orderId'], tx.reference)
        self.assertEqual(payload['buyer']['email'], self.partner.email)

    def test_invoice_creation_without_email(self):
        """Test invoice creation without partner email."""
        partner = self.env['res.partner'].create({'name': 'No Email Buyer'})
        tx = self._create_transaction('redirect', partner_id=partner.id)
        with patch(MAKE_REQUEST, return_value={'id': 'invoice_456'}) as mock_request:
            values = tx._get_specific_rendering_values({})
        self.assertEqual(values['invoice_id'], 'invoice_456')
        self.assertNotIn('buyer', mock_request.call_args.kwargs['payload'])

    @mute_logger('odoo.addons.bitpay_payment_gateway.models.payment_transaction')
    def test_invoice_creation_failure(self):
        """Test invoice creation failure when the invoice id is missing."""
        tx = self._create_transaction('redirect')
        with patch(MAKE_REQUEST, return_value={}), self.assertRaises(ValidationError):
            tx._get_specific_rendering_values({})

    # === Reference and amount extraction === #

    def test_extract_reference(self):
        """Test extraction of the reference from IPN, invoice and return data."""
        Tx = self.env['payment.transaction']
        self.assertEqual(Tx._extract_reference('bitpay', self.notification_data), self.reference)
        self.assertEqual(Tx._extract_reference('bitpay', self.invoice_data), self.reference)
        self.assertEqual(Tx._extract_reference('bitpay', {'ref': self.reference}), self.reference)
        self.assertIsNone(Tx._extract_reference('bitpay', {'data': {}}))

    def test_search_by_reference(self):
        """Test that the transaction is found from the IPN data."""
        tx = self._create_bitpay_transaction()
        found = self.env['payment.transaction']._search_by_reference(
            'bitpay', self.notification_data
        )
        self.assertEqual(found, tx)

    def test_extract_amount_data(self):
        """Test extraction of the amount and currency from the verified invoice."""
        tx = self._create_bitpay_transaction()
        amount_data = tx._extract_amount_data(self.invoice_data)
        self.assertEqual(amount_data['amount'], self.amount)
        self.assertEqual(amount_data['currency_code'], 'USD')

    def test_extract_amount_data_has_no_fallback(self):
        """A missing price is not replaced by the transaction amount."""
        tx = self._create_bitpay_transaction()
        amount_data = tx._extract_amount_data({'status': 'complete'})
        self.assertIsNone(amount_data['amount'])
        self.assertIsNone(amount_data['currency_code'])

    # === State updates === #

    def test_status_mappings(self):
        """Test the transaction state for every BitPay invoice status."""
        status_mappings = [
            ('new', 'pending'),
            ('paid', 'done'),
            ('confirmed', 'done'),
            ('complete', 'done'),
            ('expired', 'cancel'),
            ('invalid', 'cancel'),
            ('unknown', 'draft'),
        ]
        for bitpay_status, expected_state in status_mappings:
            with self.subTest(status=bitpay_status):
                tx = self._create_bitpay_transaction(reference=f'TEST_TX_{bitpay_status}')
                tx.with_context(payment_safe_write=True)._apply_updates(
                    dict(self.invoice_data, status=bitpay_status)
                )
                self.assertEqual(tx.state, expected_state)

    def test_process_validates_amount(self):
        """Test that processing a verified invoice with another amount sets an error."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        tx.with_context(payment_safe_write=True)._process(dict(self.invoice_data, price=1.0))
        self.assertEqual(tx.state, 'error')

    def test_process_confirms_transaction(self):
        """Test that processing a verified paid invoice confirms the transaction."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        tx.with_context(payment_safe_write=True)._process(self.invoice_data)
        self.assertEqual(tx.state, 'done')

    # === Live invoice synchronization === #

    def test_sync_records_verified_invoice(self):
        """Test that the fetched invoice is recorded for processing."""
        self._disable_process_patcher()
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=self.invoice_data) as mock_fetch:
            self.assertTrue(tx._bitpay_sync_live_invoice_status())
        mock_fetch.assert_called_once_with(self.invoice_id)
        self.assertEqual(len(tx.payment_data_ids), 1)
        self._run_processing()
        self.assertEqual(tx.state, 'done')

    def test_sync_rejects_invoice_of_another_order(self):
        """Test that an invoice belonging to another order is not recorded."""
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, return_value=dict(self.invoice_data, orderId='OTHER')):
            self.assertFalse(tx._bitpay_sync_live_invoice_status())
        self.assertFalse(tx.payment_data_ids)

    def test_sync_without_invoice_reference(self):
        """Test that nothing is fetched when the transaction has no BitPay invoice."""
        tx = self._create_transaction('redirect')
        with patch(FETCH_INVOICE) as mock_fetch:
            self.assertFalse(tx._bitpay_sync_live_invoice_status())
        mock_fetch.assert_not_called()

    def test_sync_without_provider_token(self):
        """Test that nothing is fetched without a POS token."""
        self.provider.bitpay_pos_token = False
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE) as mock_fetch:
            self.assertFalse(tx._bitpay_sync_live_invoice_status())
        mock_fetch.assert_not_called()

    def test_sync_api_error(self):
        """Test that an API error is handled without crashing."""
        tx = self._create_bitpay_transaction()
        with patch(FETCH_INVOICE, side_effect=ValidationError('BitPay API Error')):
            self.assertFalse(tx._bitpay_sync_live_invoice_status())
        self.assertEqual(tx.state, 'draft')

    def test_sync_requires_single_record(self):
        """Test the ensure_one behaviour."""
        tx1 = self._create_bitpay_transaction(reference='BITPAY-TEST-001')
        tx2 = self._create_bitpay_transaction(reference='BITPAY-TEST-002')
        with self.assertRaises(ValueError):
            (tx1 | tx2)._bitpay_sync_live_invoice_status()
