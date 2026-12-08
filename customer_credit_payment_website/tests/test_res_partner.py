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
class TestResPartner(TransactionCase):
    """Test cases for the res.partner extension."""

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': 'Test Credit Partner',
        })

    def test_credit_amount_zero_when_no_details(self):
        """Test that credit_amount is 0 when no credit.details exist."""
        self.assertAlmostEqual(self.partner.credit_amount, 0.0)

    def test_credit_amount_computed_from_details(self):
        """Test credit_amount is computed from credit.details."""
        self.env['credit.details'].create({
            'customer_id': self.partner.id,
            'credit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'amount': 750.0,
                'previous_credit_amount': 0.0,
                'updated_amount': 750.0,
            })],
        })
        self.partner.invalidate_recordset()
        self.assertAlmostEqual(self.partner.credit_amount, 750.0)

    def test_allow_credit_amount_default_false(self):
        """Test allow_credit_amount defaults to False."""
        self.assertFalse(self.partner.allow_credit_amount)

    def test_allow_credit_amount_can_be_set_true(self):
        """Test allow_credit_amount can be set to True."""
        self.partner.allow_credit_amount = True
        self.assertTrue(self.partner.allow_credit_amount)

    def test_credit_details_action_returns_dict(self):
        """Test credit_details() returns an action window dict."""
        action = self.partner.credit_details()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'credit.details')
        self.assertIn(('customer_id', '=', self.partner.id), action['domain'])

    def test_cust_credit_line_ids(self):
        """Test cust_credit_line_ids links credit.detail.lines to partner."""
        credit_detail = self.env['credit.details'].create({
            'customer_id': self.partner.id,
            'credit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'amount': 300.0,
                'previous_credit_amount': 0.0,
                'updated_amount': 300.0,
            })],
        })
        self.partner.invalidate_recordset()
        self.assertTrue(self.partner.cust_credit_line_ids)
        self.assertEqual(
            self.partner.cust_credit_line_ids[0].credit_id, credit_detail)

    def test_customer_credit_details_model(self):
        """Test CustomerCreditDetails model creation."""
        credit_line = self.env['credit.detail.lines'].create({
            'customer_id': self.partner.id,
            'amount': 100.0,
        })
        ccd = self.env['customer.credit.details'].create({
            'customer_credit_id': self.partner.id,
            'customer_credit_details_id': credit_line.id,
            'amount': 100.0,
            'previous_credit_amount': 0.0,
            'updated_amount': 100.0,
        })
        self.assertEqual(ccd.customer_credit_id, self.partner)
        self.assertAlmostEqual(ccd.amount, 100.0)

    def test_account_payment_customer_field(self):
        """Test that account.payment has the customer_credit_payment_id field."""
        bank_journal = self.env['account.journal'].search(
            [('type', '=', 'bank')], limit=1)
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner.id,
            'amount': 50.0,
            'journal_id': bank_journal.id,
            'customer_credit_payment_id': self.partner.id,
        })
        self.assertEqual(payment.customer_credit_payment_id, self.partner)
