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
from unittest.mock import MagicMock, patch
import uuid

import requests

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.pesapal_payment_gateway.tests.common import PesapalCommon


@tagged('post_install', '-at_install')
class TestPesapalPaymentTransaction(PesapalCommon):
    """Tests for Pesapal payment.transaction methods."""

    def _mock_response(self, json_data, raise_error=None):
        mock_resp = MagicMock()
        mock_resp.json.return_value = json_data
        if raise_error:
            mock_resp.raise_for_status.side_effect = raise_error
        else:
            mock_resp.raise_for_status.return_value = None
        return mock_resp

    def test_get_specific_rendering_values_non_pesapal(self):
        """Non-pesapal transactions fall back to base rendering values."""
        tx = self._create_transaction(
            flow='redirect',
            provider_id=self.dummy_provider.id,
            payment_method_id=self.pm_unknown.id,
        )
        res = tx._get_specific_rendering_values({})
        self.assertIsInstance(res, dict)

    def test_get_specific_rendering_values_auth_failure(self):
        """Missing access token raises ValidationError."""
        tx = self._create_transaction(flow='redirect', reference='PESA-AUTH-FAIL')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            return_value=self._mock_response({}),
        ):
            with self.assertRaises(ValidationError):
                tx._get_specific_rendering_values({})

    def test_authenticate_payment_request_exception(self):
        """RequestException during authentication returns None."""
        tx = self._create_transaction(flow='redirect', reference='PESA-AUTH-ERR')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            side_effect=requests.exceptions.RequestException('timeout'),
        ):
            self.assertIsNone(tx.authenticate_payment())

    def test_get_specific_rendering_values_success(self):
        """Full rendering flow authenticates, registers IPN, submits order."""
        tx = self._create_transaction(
            flow='redirect',
            reference='PESA-OK-001',
        )
        tx.partner_phone = '+32 12 34 56 78'
        responses = [
            self._mock_response({'token': 'tok-123'}),
            self._mock_response({'ipn_id': 'ipn-456'}),
            self._mock_response({
                'order_tracking_id': 'trk-789',
                'redirect_url': 'https://cybqa.pesapal.com/iframe/123',
            }),
        ]
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            side_effect=responses,
        ):
            res = tx._get_specific_rendering_values({})

        self.assertEqual(res['token'], 'tok-123')
        self.assertTrue(res['api_url'].endswith('/payment/pesapal/response'))
        self.assertEqual(res['data']['order_tracking_id'], 'trk-789')
        self.assertEqual(
            res['data']['redirect_url'],
            'https://cybqa.pesapal.com/iframe/123',
        )
        self.assertEqual(
            res['data']['billing_address']['phone_number'],
            '12 34 56 78',
        )
        # provider_reference must be a valid UUID matching order_data['id']
        uuid.UUID(tx.provider_reference)
        self.assertEqual(tx.provider_reference, res['data']['id'])

    def test_register_ipn_url_request_exception(self):
        """RequestException during IPN registration returns None."""
        tx = self._create_transaction(flow='redirect', reference='PESA-IPN-ERR')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            side_effect=requests.exceptions.RequestException('ipn error'),
        ):
            self.assertIsNone(tx._pesapal_register_ipn_url('tok-123'))

    def test_submit_order_request_missing_phone_and_error(self):
        """Missing phone raises ValidationError; RequestException returns None."""
        tx = self._create_transaction(
            flow='redirect',
            reference='PESA-SUB-ERR',
        )
        tx.partner_phone = False
        with self.assertRaises(ValidationError):
            tx._pesapal_submit_order_request('tok', 'http://localhost', 'ipn-1')

        tx.partner_phone = '+32470112233'
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            side_effect=requests.exceptions.RequestException('submit error'),
        ):
            self.assertIsNone(
                tx._pesapal_submit_order_request('tok', 'http://localhost', 'ipn-1')
            )

    def test_provider_urls_test_live_and_custom(self):
        """Provider selects sandbox vs live URLs by state and honours custom URLs."""
        self.pesapal.state = 'test'
        self.assertIn(
            'cybqa.pesapal.com',
            self.pesapal._pesapal_get_api_url('token_request_url'),
        )
        self.pesapal.state = 'enabled'
        self.assertIn(
            'pay.pesapal.com',
            self.pesapal._pesapal_get_api_url('token_request_url'),
        )
        self.pesapal.token_request_url = 'https://custom.example.com/token'
        self.assertEqual(
            self.pesapal._pesapal_get_api_url('token_request_url'),
            'https://custom.example.com/token',
        )

    def test_extract_reference_and_amount_data(self):
        """_extract_reference and _extract_amount_data handle pesapal and others."""
        self.assertEqual(
            self.env['payment.transaction']._extract_reference(
                'pesapal', {'OrderMerchantReference': 'UUID-1'}
            ),
            'UUID-1',
        )
        self.assertEqual(
            self.env['payment.transaction']._extract_reference(
                'none', {'reference': 'REF-1'}
            ),
            'REF-1',
        )

        tx_pesapal = self._create_transaction(flow='redirect', reference='PESA-AMT')
        self.assertIsNone(tx_pesapal._extract_amount_data({}))

        tx_other = self._create_transaction(
            flow='redirect',
            reference='OTHER-AMT',
            provider_id=self.dummy_provider.id,
            payment_method_id=self.pm_unknown.id,
        )
        self.assertEqual(
            tx_other._extract_amount_data({'amount': 10.0, 'currency': 'EUR'}),
            {},
        )

    def test_search_by_reference(self):
        """_search_by_reference finds by provider_reference or reference fallback."""
        tx = self._create_transaction(
            flow='redirect',
            reference='PESA-SEARCH-1',
            provider_reference='uuid-search-1',
        )
        found = self.env['payment.transaction']._search_by_reference(
            'pesapal', {'OrderMerchantReference': 'uuid-search-1'}
        )
        self.assertEqual(found, tx)

        # Fallback by reference
        found_fallback = self.env['payment.transaction']._search_by_reference(
            'pesapal', {'OrderMerchantReference': 'PESA-SEARCH-1'}
        )
        self.assertEqual(found_fallback, tx)

        # Missing reference raises ValidationError
        with self.assertRaises(ValidationError):
            self.env['payment.transaction']._search_by_reference('pesapal', {})

        # Unknown reference raises ValidationError
        with self.assertRaises(ValidationError):
            self.env['payment.transaction']._search_by_reference(
                'pesapal', {'OrderMerchantReference': 'DOES-NOT-EXIST'}
            )

        # Non-pesapal delegates to super
        tx_other = self._create_transaction(
            flow='redirect',
            reference='OTHER-SEARCH-1',
            provider_id=self.dummy_provider.id,
            payment_method_id=self.pm_unknown.id,
        )
        self.assertEqual(
            self.env['payment.transaction']._search_by_reference(
                'none', {'reference': 'OTHER-SEARCH-1'}
            ),
            tx_other,
        )

    def test_apply_updates_statuses(self):
        """_apply_updates transitions state according to Pesapal status API."""
        for status_desc, expected_state in [
            ('Completed', 'done'),
            ('Failed', 'cancel'),
            ('Invalid', 'cancel'),
            ('Reversed', 'cancel'),
            ('Pending', 'pending'),
        ]:
            tx = self._create_transaction(
                flow='redirect',
                reference=f'PESA-ST-{status_desc}',
            )
            with patch(
                'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
                return_value=self._mock_response({'token': 'tok-ok'}),
            ), patch(
                'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.get',
                return_value=self._mock_response(
                    {'payment_status_description': status_desc}
                ),
            ):
                tx._apply_updates({'OrderTrackingId': f'TRK-{status_desc}'})
            self.assertEqual(tx.state, expected_state)

    def test_apply_updates_error_cases(self):
        """_apply_updates sets error on auth failure, missing tracking, or HTTP error."""
        # 1. Auth failure
        tx_auth = self._create_transaction(flow='redirect', reference='PESA-ERR-AUTH')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            return_value=self._mock_response({}),
        ):
            tx_auth._apply_updates({'OrderTrackingId': 'TRK-1'})
        self.assertEqual(tx_auth.state, 'error')

        # 2. Missing OrderTrackingId
        tx_notrk = self._create_transaction(flow='redirect', reference='PESA-ERR-TRK')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            return_value=self._mock_response({'token': 'tok-ok'}),
        ):
            tx_notrk._apply_updates({})
        self.assertEqual(tx_notrk.state, 'error')

        # 3. RequestException on status GET
        tx_get_err = self._create_transaction(flow='redirect', reference='PESA-ERR-GET')
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            return_value=self._mock_response({'token': 'tok-ok'}),
        ), patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.get',
            side_effect=requests.exceptions.RequestException('network error'),
        ):
            tx_get_err._apply_updates({'OrderTrackingId': 'TRK-ERR'})
        self.assertEqual(tx_get_err.state, 'error')

        # 4. Non-pesapal delegates to super
        tx_other = self._create_transaction(
            flow='redirect',
            reference='OTHER-APPLY',
            provider_id=self.dummy_provider.id,
            payment_method_id=self.pm_unknown.id,
        )
        tx_other._apply_updates({})
