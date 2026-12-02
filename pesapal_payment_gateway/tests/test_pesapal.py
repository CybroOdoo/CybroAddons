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
from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.payment.tests.common import PaymentCommon


@tagged('post_install', '-at_install')
class TestPesapalPayment(PaymentCommon):
    """Test suite for Pesapal Payment Gateway integration."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pesapal = cls._prepare_provider(
            'pesapal',
            update_values={
                'pesapal_consumer_key': 'test_consumer_key',
                'pesapal_consumer_secret': 'test_consumer_secret',
            },
        )
        cls.provider = cls.pesapal
        cls.pesapal_method = cls.env.ref(
            'pesapal_payment_gateway.payment_method_pesapal',
            raise_if_not_found=False,
        )
        if cls.pesapal_method:
            cls.payment_method_id = cls.pesapal_method.id

    def test_provider_default_methods_and_urls(self):
        """Test provider default payment methods and URLs."""
        self.assertEqual(
            self.pesapal._get_default_payment_method_codes(),
            {'pesapal'},
        )
        self.assertEqual(
            self.dummy_provider._get_default_payment_method_codes(),
            set(),
        )
        self.assertTrue(self.pesapal.token_request_url)
        self.assertTrue(self.pesapal.token_register_url)
        self.assertTrue(self.pesapal.payment_submit_url)
        self.assertTrue(self.pesapal.payment_status_url)

    def test_authenticate_payment_success(self):
        """Test successful access token retrieval."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {'token': 'mock_access_token_123'}
        mock_response.raise_for_status = MagicMock()
        with patch('requests.post', return_value=mock_response):
            token = tx.authenticate_payment()
            self.assertEqual(token, 'mock_access_token_123')

    def test_authenticate_payment_failure_empty_token(self):
        """Test access token retrieval when token is missing in response."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {'error': 'unauthorized'}
        mock_response.raise_for_status = MagicMock()
        with patch('requests.post', return_value=mock_response):
            token = tx.authenticate_payment()
            self.assertIsNone(token)

    def test_authenticate_payment_request_exception(self):
        """Test access token retrieval when request raises an exception."""
        tx = self._create_transaction(flow='redirect')
        with patch('requests.post', side_effect=requests.exceptions.RequestException):
            token = tx.authenticate_payment()
            self.assertIsNone(token)

    def test_pesapal_register_ipn_url_success(self):
        """Test IPN registration success."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {'ipn_id': 'ipn_uuid_456'}
        mock_response.raise_for_status = MagicMock()
        with patch('requests.post', return_value=mock_response), \
             patch.object(
                 type(tx),
                 '_pesapal_submit_order_request',
                 return_value={'api_url': 'https://example.com'},
             ) as mock_submit:
            result = tx._pesapal_register_ipn_url(token='mock_token')
            self.assertEqual(result, {'api_url': 'https://example.com'})
            mock_submit.assert_called_once()

    def test_pesapal_register_ipn_url_exception(self):
        """Test IPN registration handling of request exception gracefully falls back."""
        tx = self._create_transaction(flow='redirect')
        with patch('requests.post', side_effect=requests.exceptions.RequestException), \
             patch.object(
                 type(tx),
                 '_pesapal_submit_order_request',
                 return_value={'api_url': 'https://example.com'},
             ) as mock_submit:
            result = tx._pesapal_register_ipn_url(token='mock_token')
            self.assertEqual(result, {'api_url': 'https://example.com'})
            mock_submit.assert_called_once()

    def test_pesapal_submit_order_request_missing_phone(self):
        """Test submit order request raises ValidationError when phone is missing."""
        partner = self.env['res.partner'].create({
            'name': 'No Phone Partner',
            'country_id': self.country_belgium.id,
        })
        tx = self._create_transaction(
            flow='redirect',
            partner_id=partner.id,
            reference='tx-no-phone',
        )
        with self.assertRaises(ValidationError):
            tx._pesapal_submit_order_request('token', 'https://example.com', 'ipn_id')

    def test_pesapal_submit_order_request_success(self):
        """Test submit order request success with phone normalization."""
        tx = self._create_transaction(flow='redirect')
        tx.partner_id.write({
            'phone': '+254712345678',
            'email': 'buyer@example.com',
        })
        tx.partner_id.country_id.write({
            'phone_code': 254,
            'code': 'KE',
        })
        tx.invalidate_recordset(['partner_phone'])
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'order_tracking_id': 'track_abc_123',
            'redirect_url': 'https://cybqa.pesapal.com/pay?OrderTrackingId=track_abc_123',
        }
        mock_response.raise_for_status = MagicMock()
        with patch('requests.post', return_value=mock_response):
            result = tx._pesapal_submit_order_request(
                token='mock_token',
                odoo_base_url='https://odoo.example.com',
                ipn_id='ipn_123',
            )
            self.assertIsNotNone(result)
            self.assertIn('api_url', result)
            self.assertIn('url_params', result)
            self.assertEqual(result['http_method'], 'get')
            self.assertEqual(result['url_params'], {'OrderTrackingId': 'track_abc_123'})
            self.assertTrue(tx.provider_reference)

    def test_pesapal_submit_order_request_api_error(self):
        """Test submit order request raises ValidationError when API returns error dict."""
        tx = self._create_transaction(flow='redirect')
        tx.partner_id.write({'phone': '123456789'})
        tx.invalidate_recordset(['partner_phone'])
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'error': {'message': 'Invalid credentials'},
            'status': '500',
        }
        mock_response.raise_for_status = MagicMock()
        with patch('requests.post', return_value=mock_response):
            with self.assertRaises(ValidationError):
                tx._pesapal_submit_order_request('token', 'https://example.com', 'ipn_id')

    def test_pesapal_submit_order_request_exception(self):
        """Test submit order request handling of request exception raises ValidationError."""
        tx = self._create_transaction(flow='redirect')
        tx.partner_id.write({'phone': '123456789'})
        tx.invalidate_recordset(['partner_phone'])
        with patch('requests.post', side_effect=requests.exceptions.RequestException):
            with self.assertRaises(ValidationError):
                tx._pesapal_submit_order_request('token', 'https://example.com', 'ipn_id')

    def test_get_specific_rendering_values_non_pesapal(self):
        """Test rendering values for non-pesapal provider returns super."""
        self.provider = self.dummy_provider
        tx = self._create_transaction(flow='redirect', reference='tx-dummy-render')
        res = tx._get_specific_rendering_values({})
        self.assertIsInstance(res, dict)

    def test_get_specific_rendering_values_auth_failure(self):
        """Test rendering values raises ValidationError when auth fails."""
        tx = self._create_transaction(flow='redirect')
        with patch.object(type(tx), 'authenticate_payment', return_value=None):
            with self.assertRaises(ValidationError):
                tx._get_specific_rendering_values({})

    def test_get_specific_rendering_values_success(self):
        """Test rendering values success path."""
        tx = self._create_transaction(flow='redirect')
        expected = {'api_url': 'https://pesapal.com/pay', 'data': {}}
        with patch.object(type(tx), 'authenticate_payment', return_value='token_abc'), \
             patch.object(type(tx), '_pesapal_register_ipn_url', return_value=expected):
            res = tx._get_specific_rendering_values({})
            self.assertEqual(res, expected)

    def test_extract_reference(self):
        """Test extracting reference from payment data."""
        tx = self._create_transaction(flow='redirect')
        payment_data = {'OrderMerchantReference': 'uuid-ref-1234'}
        ref = tx._extract_reference('pesapal', payment_data)
        self.assertEqual(ref, 'uuid-ref-1234')

        # Other provider delegates to base
        dummy_ref = tx._extract_reference('none', {'reference': 'dummy_ref'})
        self.assertEqual(dummy_ref, 'dummy_ref')

    def test_search_by_reference_by_provider_reference(self):
        """Test searching transaction by provider_reference."""
        tx = self._create_transaction(flow='redirect')
        tx.with_context(payment_safe_write=True).write({
            'provider_reference': 'uuid-provider-ref-999',
        })
        payment_data = {'OrderMerchantReference': 'uuid-provider-ref-999'}
        found = self.env['payment.transaction']._search_by_reference('pesapal', payment_data)
        self.assertEqual(found, tx)

    def test_search_by_reference_by_reference_fallback(self):
        """Test searching transaction by reference as fallback."""
        tx = self._create_transaction(flow='redirect')
        payment_data = {'OrderMerchantReference': tx.reference}
        found = self.env['payment.transaction']._search_by_reference('pesapal', payment_data)
        self.assertEqual(found, tx)

    def test_search_by_reference_missing_reference(self):
        """Test searching with missing merchant reference raises ValidationError."""
        with self.assertRaises(ValidationError):
            self.env['payment.transaction']._search_by_reference('pesapal', {})

    def test_search_by_reference_not_found(self):
        """Test searching when no transaction exists raises ValidationError."""
        payment_data = {'OrderMerchantReference': 'non_existent_ref'}
        with self.assertRaises(ValidationError):
            self.env['payment.transaction']._search_by_reference('pesapal', payment_data)

    def test_search_by_reference_non_pesapal(self):
        """Test searching for non-pesapal provider delegates to super."""
        self.provider = self.dummy_provider
        tx = self._create_transaction(flow='redirect', reference='tx-dummy-search')
        found = self.env['payment.transaction']._search_by_reference(
            'none', {'reference': tx.reference},
        )
        self.assertEqual(found, tx)

    def test_extract_amount_data(self):
        """Test amount data extraction returns None for pesapal."""
        tx = self._create_transaction(flow='redirect')
        self.assertIsNone(tx._extract_amount_data({'amount': 100}))

        self.provider = self.dummy_provider
        tx_dummy = self._create_transaction(flow='redirect', reference='tx-dummy-amount')
        res = tx_dummy._extract_amount_data({'amount': 100})
        self.assertEqual(res, {})

    def test_apply_updates_non_pesapal(self):
        """Test _apply_updates for non-pesapal provider."""
        self.provider = self.dummy_provider
        tx = self._create_transaction(flow='redirect', reference='tx-dummy-apply')
        tx.with_context(payment_safe_write=True)._apply_updates({})

    def test_apply_updates_auth_failure(self):
        """Test _apply_updates sets error when authenticate_payment fails."""
        tx = self._create_transaction(flow='redirect')
        with patch.object(type(tx), 'authenticate_payment', return_value=None):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'error')

    def test_apply_updates_missing_tracking_id(self):
        """Test _apply_updates sets error when OrderTrackingId is missing."""
        tx = self._create_transaction(flow='redirect')
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'):
            tx.with_context(payment_safe_write=True)._apply_updates({})
            self.assertEqual(tx.state, 'error')

    def test_apply_updates_status_request_exception(self):
        """Test _apply_updates sets error when status request fails."""
        tx = self._create_transaction(flow='redirect')
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', side_effect=requests.exceptions.RequestException('Timeout')):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'error')

    def test_apply_updates_status_completed(self):
        """Test _apply_updates sets done state when status is Completed."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'payment_status_description': 'Completed',
        }
        mock_response.raise_for_status = MagicMock()
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', return_value=mock_response):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'done')

    def test_apply_updates_status_failed(self):
        """Test _apply_updates sets cancel state when status is Failed."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'payment_status_description': 'Failed',
        }
        mock_response.raise_for_status = MagicMock()
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', return_value=mock_response):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'cancel')

    def test_apply_updates_status_invalid_uppercase(self):
        """Test _apply_updates sets cancel when Pesapal returns INVALID / status_code 0."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'payment_status_description': 'INVALID',
            'status_code': 0,
            'error': {
                'code': 'payment_details_not_found',
                'message': 'Pending Payment',
            },
        }
        mock_response.raise_for_status = MagicMock()
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', return_value=mock_response):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'cancel')
            self.assertIn('Pending Payment', tx.state_message)

    def test_apply_updates_status_completed_code(self):
        """Test _apply_updates sets done state on COMPLETED / status_code 1."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'payment_status_description': 'COMPLETED',
            'status_code': 1,
        }
        mock_response.raise_for_status = MagicMock()
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', return_value=mock_response):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'done')

    def test_provider_write_resets_ipn(self):
        """Test changing Pesapal credentials resets cached IPN ID and URL."""
        self.pesapal.write({
            'pesapal_ipn_id': 'cached_ipn_1',
            'pesapal_ipn_url': 'https://example.com/ipn',
        })
        self.assertEqual(self.pesapal.pesapal_ipn_id, 'cached_ipn_1')
        self.pesapal.write({'pesapal_consumer_key': 'new_consumer_key'})
        self.assertFalse(self.pesapal.pesapal_ipn_id)
        self.assertFalse(self.pesapal.pesapal_ipn_url)

    def test_apply_updates_status_pending(self):
        """Test _apply_updates sets pending state when status is Pending."""
        tx = self._create_transaction(flow='redirect')
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'payment_status_description': 'Pending',
        }
        mock_response.raise_for_status = MagicMock()
        with patch.object(type(tx), 'authenticate_payment', return_value='token_123'), \
             patch('requests.get', return_value=mock_response):
            tx.with_context(payment_safe_write=True)._apply_updates({'OrderTrackingId': 'track_123'})
            self.assertEqual(tx.state, 'pending')
