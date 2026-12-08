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

from odoo.tests import tagged

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.pesapal_payment_gateway.tests.common import PesapalCommon


@tagged('post_install', '-at_install')
class TestPesapalController(PesapalCommon, PaymentHttpCommon):
    """Tests for Pesapal HTTP controller routes."""

    def test_pesapal_response_redirect(self):
        """POST /payment/pesapal/response handles valid, missing, and malformed data."""
        url = self._build_url('/payment/pesapal/response')
        res = self.url_open(
            url,
            data={'data': "{'redirect_url': 'https://cybqa.pesapal.com/pay'}"},
            allow_redirects=False,
        )
        self.assertIn(res.status_code, (302, 303))
        self.assertEqual(
            res.headers.get('Location'), 'https://cybqa.pesapal.com/pay'
        )

        for payload in (
            {'data': "{}"},
            {'other': '1'},
            {'data': "{invalid"},
            {'data': "[1, 2]"},
        ):
            res_fallback = self.url_open(
                url,
                data=payload,
                allow_redirects=False,
            )
            self.assertIn(res_fallback.status_code, (302, 303))
            self.assertTrue(
                res_fallback.headers.get('Location', '').endswith('/payment/status')
            )

    def test_pesapal_return_url(self):
        """GET /payment/pesapal/_return_url processes notification and redirects."""
        tx = self._create_transaction(
            flow='redirect',
            reference='PESA-CTRL-001',
            provider_reference='uuid-ctrl-001',
        )
        auth_resp = MagicMock()
        auth_resp.json.return_value = {'token': 'tok-ctrl'}
        auth_resp.raise_for_status.return_value = None

        status_resp = MagicMock()
        status_resp.json.return_value = {'payment_status_description': 'Completed'}
        status_resp.raise_for_status.return_value = None

        url = self._build_url(
            '/payment/pesapal/_return_url'
            '?OrderTrackingId=TRK-CTRL-1'
            '&OrderMerchantReference=uuid-ctrl-001'
            '&OrderNotificationType=CALLBACK'
        )
        with patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.post',
            return_value=auth_resp,
        ), patch(
            'odoo.addons.pesapal_payment_gateway.models.payment_transaction.requests.get',
            return_value=status_resp,
        ):
            res = self.url_open(url, allow_redirects=False)

        self.assertIn(res.status_code, (302, 303))
        self.assertTrue(res.headers.get('Location', '').endswith('/payment/status'))
        self.assertEqual(tx.state, 'done')
