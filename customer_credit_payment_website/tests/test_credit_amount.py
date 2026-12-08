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
class TestCreditAmount(TransactionCase):
    """Test cases for the credit.amount model."""

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': 'Test Customer Credit Amount',
        })
        self.credit_amount = self.env['credit.amount'].create({
            'customer_id': self.partner.id,
            'amount': 500.0,
        })

    def test_credit_amount_creation(self):
        """Test that a credit.amount record can be created correctly."""
        self.assertEqual(self.credit_amount.state, 'to_approve')
        self.assertFalse(self.credit_amount.hide_approve)
        self.assertEqual(self.credit_amount.amount, 500.0)
        self.assertEqual(self.credit_amount.customer_id, self.partner)

    def test_action_approve_creates_credit_details(self):
        """Test action_approve creates a new credit.details when none exists."""
        self.credit_amount.action_approve()
        self.assertEqual(self.credit_amount.state, 'approved')
        self.assertTrue(self.credit_amount.hide_approve)
        credit_detail = self.env['credit.details'].search(
            [('customer_id', '=', self.partner.id)])
        self.assertTrue(credit_detail)
        self.assertEqual(len(credit_detail.credit_details_ids), 1)
        self.assertEqual(credit_detail.credit_details_ids[0].amount, 500.0)
        self.assertEqual(
            credit_detail.credit_details_ids[0].previous_credit_amount, 0.0)

    def test_action_approve_updates_existing_credit_details(self):
        """Test action_approve appends a line when credit.details already exists."""
        self.credit_amount.action_approve()
        credit_detail = self.env['credit.details'].search(
            [('customer_id', '=', self.partner.id)])
        self.assertEqual(len(credit_detail.credit_details_ids), 1)

        second_credit = self.env['credit.amount'].create({
            'customer_id': self.partner.id,
            'amount': 300.0,
        })
        second_credit.action_approve()
        self.assertEqual(second_credit.state, 'approved')
        credit_detail.invalidate_recordset()
        self.assertEqual(len(credit_detail.credit_details_ids), 2)
        last_line = credit_detail.credit_details_ids[-1]
        self.assertEqual(last_line.amount, 300.0)
        self.assertEqual(last_line.previous_credit_amount, 500.0)

    def test_credit_amount_default_state(self):
        """Test default state is to_approve."""
        new_credit = self.env['credit.amount'].create({
            'customer_id': self.partner.id,
            'amount': 100.0,
        })
        self.assertEqual(new_credit.state, 'to_approve')

    def test_credit_amount_approve_sets_hide_approve(self):
        """Test that approving sets hide_approve to True."""
        self.assertFalse(self.credit_amount.hide_approve)
        self.credit_amount.action_approve()
        self.assertTrue(self.credit_amount.hide_approve)

    def test_credit_amount_zero_amount(self):
        """Test that a zero amount record can be approved."""
        credit = self.env['credit.amount'].create({
            'customer_id': self.partner.id,
            'amount': 0.0,
        })
        credit.action_approve()
        self.assertEqual(credit.state, 'approved')
