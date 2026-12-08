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
class TestCreditPayment(TransactionCase):
    """Test cases for the credit.payment transient model."""

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': 'Test Credit Payment Partner',
        })
        self.credit_detail = self.env['credit.details'].create({
            'customer_id': self.partner.id,
            'credit_details_ids': [(0, 0, {
                'customer_id': self.partner.id,
                'amount': 800.0,
                'previous_credit_amount': 0.0,
                'updated_amount': 800.0,
            })],
        })
        self.bank_journal = self.env['account.journal'].search(
            [('type', '=', 'bank')], limit=1)

    def test_credit_payment_creation(self):
        """Test that a credit.payment wizard record can be created."""
        wizard = self.env['credit.payment'].create({
            'partner_id': self.partner.id,
            'credit_amount': 100.0,
            'payment_journal': self.bank_journal.id,
            'credit_detail_id': self.credit_detail.id,
        })
        self.assertEqual(wizard.credit_amount, 100.0)
        self.assertEqual(wizard.partner_id, self.partner)
        self.assertEqual(wizard.credit_detail_id, self.credit_detail)

    def test_action_submit_creates_payment(self):
        """Test action_submit creates an account.payment and posts it."""
        wizard = self.env['credit.payment'].create({
            'partner_id': self.partner.id,
            'credit_amount': 150.0,
            'payment_journal': self.bank_journal.id,
            'credit_detail_id': self.credit_detail.id,
        })
        wizard.action_submit()
        payment = self.env['account.payment'].search([
            ('partner_id', '=', self.partner.id),
            ('amount', '=', 150.0),
            ('payment_type', '=', 'inbound'),
        ], limit=1)
        self.assertTrue(payment)
        self.assertIn(payment.state, ('posted', 'in_process'))

    def test_action_submit_sets_is_amount_updated(self):
        """Test action_submit sets is_amount_updated True on credit_detail."""
        wizard = self.env['credit.payment'].create({
            'partner_id': self.partner.id,
            'credit_amount': 50.0,
            'payment_journal': self.bank_journal.id,
            'credit_detail_id': self.credit_detail.id,
        })
        self.assertFalse(self.credit_detail.is_amount_updated)
        wizard.action_submit()
        self.assertTrue(self.credit_detail.is_amount_updated)

    def test_credit_payment_fields(self):
        """Test all fields of credit.payment wizard."""
        wizard = self.env['credit.payment'].create({
            'partner_id': self.partner.id,
            'credit_amount': 200.0,
            'payment_journal': self.bank_journal.id,
            'credit_detail_id': self.credit_detail.id,
        })
        self.assertEqual(wizard.payment_journal, self.bank_journal)
        self.assertEqual(wizard.partner_id, self.partner)
        self.assertAlmostEqual(wizard.credit_amount, 200.0)
