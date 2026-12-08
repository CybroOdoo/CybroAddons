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
class TestPaymentTransaction(TransactionCase):
    """Test cases for the payment.transaction extension."""

    def setUp(self):
        super().setUp()
        self.provider = self.env.ref(
            'customer_credit_payment_website.payment_provider_credit')
        self.partner = self.env['res.partner'].create({
            'name': 'Test Transaction Partner',
        })
        payment_method = self.env.ref(
            'customer_credit_payment_website.payment_method_credit_pay')
        currency = self.env.ref('base.USD')
        self.transaction = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': payment_method.id,
            'amount': 100.0,
            'currency_id': currency.id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-001',
            'operation': 'online_direct',
        })

    def test_transaction_created(self):
        """Test that a credit_pay transaction is created."""
        self.assertTrue(self.transaction)
        self.assertEqual(self.transaction.provider_code, 'credit_pay')
        self.assertAlmostEqual(self.transaction.amount, 100.0)

    def test_action_credit_pay_set_done(self):
        """Test action_credit_pay_set_done processes to done state."""
        self.transaction.action_credit_pay_set_done()
        self.assertEqual(self.transaction.state, 'done')

    def test_action_credit_pay_set_canceled(self):
        """Test action_credit_pay_set_canceled processes to cancel state."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 50.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-002',
            'operation': 'online_direct',
        })
        tx.action_credit_pay_set_canceled()
        self.assertEqual(tx.state, 'cancel')

    def test_action_credit_pay_set_error(self):
        """Test action_credit_pay_set_error processes to cancel (simulated error)."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 75.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-003',
            'operation': 'online_direct',
        })
        tx.action_credit_pay_set_error()
        self.assertIn(tx.state, ('cancel', 'error'))

    def test_action_set_done_non_credit_pay_returns_none(self):
        """Test action methods return early for non-credit_pay transactions."""
        other_provider = self.env['payment.provider'].search(
            [('code', '!=', 'credit_pay')], limit=1)
        if other_provider:
            payment_method = self.env['payment.method'].search(
                [('provider_ids', 'in', other_provider.ids)], limit=1)
            if payment_method:
                other_tx = self.env['payment.transaction'].create({
                    'provider_id': other_provider.id,
                    'payment_method_id': payment_method.id,
                    'amount': 10.0,
                    'currency_id': self.env.ref('base.USD').id,
                    'partner_id': self.partner.id,
                    'reference': 'TEST-TX-OTHER-001',
                    'operation': 'online_direct',
                })
                result = other_tx.action_credit_pay_set_done()
                self.assertIsNone(result)

    def test_extract_amount_data_credit_pay(self):
        """Test _extract_amount_data returns None for credit_pay."""
        result = self.transaction._extract_amount_data({})
        self.assertIsNone(result)

    def test_apply_updates_pending(self):
        """Test _apply_updates sets transaction to pending state."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 60.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-004',
            'operation': 'online_direct',
        })
        tx._apply_updates({'simulated_state': 'pending'})
        self.assertEqual(tx.state, 'pending')

    def test_apply_updates_done(self):
        """Test _apply_updates sets transaction to done state."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 80.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-005',
            'operation': 'online_direct',
        })
        tx._apply_updates({'simulated_state': 'done'})
        self.assertEqual(tx.state, 'done')

    def test_apply_updates_cancel(self):
        """Test _apply_updates sets transaction to cancel state."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 90.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-006',
            'operation': 'online_direct',
        })
        tx._apply_updates({'simulated_state': 'cancel'})
        self.assertEqual(tx.state, 'cancel')

    def test_apply_updates_error_state(self):
        """Test _apply_updates with unknown state sets error."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 40.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-007',
            'operation': 'online_direct',
        })
        tx._apply_updates({'simulated_state': 'unknown_state'})
        self.assertEqual(tx.state, 'error')

    def test_send_refund_request(self):
        """Test _send_refund_request processes as done for credit_pay."""
        self.transaction.action_credit_pay_set_done()
        refund_tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 100.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-REF-001',
            'operation': 'refund',
            'source_transaction_id': self.transaction.id,
        })
        refund_tx._send_refund_request()
        self.assertEqual(refund_tx.state, 'done')

    def test_send_void_request(self):
        """Test _send_void_request processes as cancel for credit_pay."""
        tx = self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref(
                'customer_credit_payment_website.payment_method_credit_pay').id,
            'amount': 55.0,
            'currency_id': self.env.ref('base.USD').id,
            'partner_id': self.partner.id,
            'reference': 'TEST-TX-VOID-001',
            'operation': 'online_direct',
        })
        tx._send_void_request()
        self.assertEqual(tx.state, 'cancel')

    def test_extract_token_values_already_done(self):
        """Test _extract_token_values returns empty dict when state is done."""
        self.transaction.action_credit_pay_set_done()
        result = self.transaction._extract_token_values(
            {'simulated_state': 'done', 'payment_details': 'XXXX'})
        self.assertEqual(result, {})

    def test_extract_token_values_draft(self):
        """Test _extract_token_values returns token data when state is draft."""
        result = self.transaction._extract_token_values(
            {'simulated_state': 'done', 'payment_details': 'XXXX 1234'})
        self.assertIn('payment_details', result)
        self.assertIn('provider_ref', result)
        self.assertIn('demo_simulated_state', result)

    def test_capture_manually_related_field(self):
        """Test capture_manually is correctly related to provider."""
        self.assertFalse(self.transaction.capture_manually)
