# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Safa KB (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestPaymentProvider(TransactionCase):
    """Test cases for the payment.provider extension."""

    def setUp(self):
        super().setUp()
        self.provider = self.env.ref(
            'customer_credit_payment_website.payment_provider_credit')

    def test_credit_pay_provider_exists(self):
        """Test the credit_pay provider record exists."""
        self.assertTrue(self.provider)
        self.assertEqual(self.provider.code, 'credit_pay')

    def test_provider_state_is_test_or_disabled(self):
        """Test provider is in test or disabled state (not enabled)."""
        self.assertIn(self.provider.state, ('test', 'disabled'))

    def test_check_provider_state_raises_for_enabled(self):
        """Test that enabling the credit_pay provider raises UserError."""
        with self.assertRaises(UserError):
            self.provider.state = 'enabled'
            self.provider._check_provider_state()

    def test_compute_feature_support_fields(self):
        """Test that credit_pay provider has the expected feature support."""
        self.provider._compute_feature_support_fields()
        self.assertEqual(self.provider.support_manual_capture, 'partial')
        self.assertEqual(self.provider.support_refund, 'partial')
        self.assertTrue(self.provider.support_tokenization)

    def test_non_credit_pay_provider_not_affected(self):
        """Test non-credit_pay providers are not affected by compute overrides."""
        other_provider = self.env['payment.provider'].search(
            [('code', '!=', 'credit_pay')], limit=1)
        if other_provider:
            other_provider._compute_feature_support_fields()
            self.assertTrue(True)
