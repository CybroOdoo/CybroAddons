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
class TestCreditDetails(TransactionCase):
    """Test cases for the credit.details model and its line models."""

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': 'Test Customer Credit Details',
        })
        self.credit_detail = self.env['credit.details'].create({
            'customer_id': self.partner.id,
            'credit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'amount': 1000.0,
                'previous_credit_amount': 0.0,
                'updated_amount': 1000.0,
            })],
        })

    def test_compute_credit_amount(self):
        """Test _compute_credit_amount sums up credit detail lines."""
        self.assertAlmostEqual(self.credit_detail.credit_amount, 1000.0)

    def test_compute_credit_amount_no_lines(self):
        """Test _compute_credit_amount returns 0 when no lines."""
        empty_detail = self.env['credit.details'].create({
            'customer_id': self.partner.id,
        })
        self.assertEqual(empty_detail.credit_amount, 0.0)

    def test_compute_debit_amount(self):
        """Test _compute_debit_amount sums up debit detail lines."""
        self.credit_detail.write({
            'debit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'debit_amount': -200.0,
                'previous_debit_amount': 0.0,
                'updated_amount': -200.0,
            })]
        })
        self.assertAlmostEqual(self.credit_detail.debit_amount, -200.0)

    def test_compute_debit_amount_no_lines(self):
        """Test _compute_debit_amount returns 0 when no debit lines."""
        self.assertEqual(self.credit_detail.debit_amount, 0.0)

    def test_compute_credit_details_amount(self):
        """Test _compute_credit_details_amount = credit + debit."""
        self.credit_detail.write({
            'debit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'debit_amount': -100.0,
                'previous_debit_amount': 0.0,
                'updated_amount': -100.0,
            })]
        })
        self.assertAlmostEqual(
            self.credit_detail.credit_details_amount, 1000.0 + (-100.0))

    def test_action_update_account_returns_action(self):
        """Test action_update_account returns a window action dict."""
        action = self.credit_detail.action_update_account()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'credit.payment')
        self.assertEqual(action['target'], 'new')
        self.assertIn('default_partner_id', action['context'])
        self.assertEqual(
            action['context']['default_partner_id'], self.partner.id)
        self.assertAlmostEqual(
            action['context']['default_credit_amount'], 1000.0)

    def test_action_update_account_no_lines(self):
        """Test action_update_account returns 0.0 when no credit lines."""
        empty_detail = self.env['credit.details'].create({
            'customer_id': self.partner.id,
        })
        action = empty_detail.action_update_account()
        self.assertAlmostEqual(action['context']['default_credit_amount'], 0.0)

    def test_compute_amount_updated_true(self):
        """Test _compute_amount_updated sets is_amount_updated when amount grows."""
        self.credit_detail._compute_amount_updated()
        self.assertTrue(self.credit_detail.is_amount_updated)

    def test_is_amount_updated_field(self):
        """Test is_amount_updated field default and write."""
        self.assertFalse(self.credit_detail.is_amount_updated)
        self.credit_detail.is_amount_updated = True
        self.assertTrue(self.credit_detail.is_amount_updated)

    def test_multiple_credit_lines(self):
        """Test that multiple credit lines are summed correctly."""
        self.credit_detail.write({
            'credit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'amount': 500.0,
                'previous_credit_amount': 1000.0,
                'updated_amount': 1500.0,
            })]
        })
        self.assertAlmostEqual(self.credit_detail.credit_amount, 1500.0)

    def test_credit_detail_lines_fields(self):
        """Test CreditDetailsLines fields are saved correctly."""
        line = self.credit_detail.credit_details_ids[0]
        self.assertEqual(line.amount, 1000.0)
        self.assertEqual(line.previous_credit_amount, 0.0)
        self.assertEqual(line.updated_amount, 1000.0)
        self.assertEqual(line.credit_id, self.credit_detail)

    def test_debit_detail_lines_creation(self):
        """Test DebitDetailsLines can be created."""
        self.credit_detail.write({
            'debit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'debit_amount': -300.0,
                'previous_debit_amount': 0.0,
                'updated_amount': -300.0,
            })]
        })
        self.assertEqual(len(self.credit_detail.debit_details_ids), 1)
        self.assertAlmostEqual(
            self.credit_detail.debit_details_ids[0].debit_amount, -300.0)
