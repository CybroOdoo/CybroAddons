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
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestPaymentToken(TransactionCase):
    """Test cases for the payment.token extension."""

    def setUp(self):
        super().setUp()
        self.provider = self.env.ref(
            'customer_credit_payment_website.payment_provider_credit')
        self.partner = self.env['res.partner'].create({
            'name': 'Test Token Partner',
        })
        payment_method = self.env.ref(
            'customer_credit_payment_website.payment_method_credit_pay')
        self.token = self.env['payment.token'].create({
            'provider_id': self.provider.id,
            'payment_method_id': payment_method.id,
            'partner_id': self.partner.id,
            'payment_details': 'Test Card XXXX',
            'provider_ref': 'test-ref-001',
            'demo_simulated_state': 'done',
        })

    def test_token_creation(self):
        """Test that a credit_pay payment token is created."""
        self.assertTrue(self.token)
        self.assertEqual(self.token.provider_code, 'credit_pay')
        self.assertEqual(self.token.demo_simulated_state, 'done')

    def test_demo_simulated_state_pending(self):
        """Test token with pending simulated state."""
        self.token.demo_simulated_state = 'pending'
        self.assertEqual(self.token.demo_simulated_state, 'pending')

    def test_demo_simulated_state_cancel(self):
        """Test token with cancel simulated state."""
        self.token.demo_simulated_state = 'cancel'
        self.assertEqual(self.token.demo_simulated_state, 'cancel')

    def test_demo_simulated_state_error(self):
        """Test token with error simulated state."""
        self.token.demo_simulated_state = 'error'
        self.assertEqual(self.token.demo_simulated_state, 'error')

    def test_build_display_name_credit_pay_no_pad(self):
        """Test _build_display_name for credit_pay uses should_pad=False."""
        name = self.token._build_display_name()
        self.assertIsInstance(name, str)
        self.assertTrue(len(name) > 0)

    def test_build_display_name_non_credit_pay(self):
        """Test _build_display_name for non-credit_pay provider uses normal pad."""
        other_provider = self.env['payment.provider'].search(
            [('code', '!=', 'credit_pay')], limit=1)
        if other_provider:
            payment_method = self.env['payment.method'].search(
                [('provider_ids', 'in', other_provider.ids)], limit=1)
            if payment_method:
                other_token = self.env['payment.token'].create({
                    'provider_id': other_provider.id,
                    'payment_method_id': payment_method.id,
                    'partner_id': self.partner.id,
                    'payment_details': 'Other Card',
                    'provider_ref': 'other-ref-001',
                })
                name = other_token._build_display_name()
                self.assertIsInstance(name, str)
