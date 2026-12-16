# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Budget alerts and vendor bills: activity and note at the alert
share and over budget, warning on draft bills, optional block on posting."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBudgetAlerts(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.expense_account = cls.company_data['default_account_expense']
        cls.year = date.today().year
        cls.position = cls.env['account.budget.post'].create({
            'name': 'Alert Supplies', 'account_ids': [Command.set(cls.expense_account.ids)]})
        plan = cls.env['account.analytic.plan'].create({'name': 'Alert Plan'})
        cls.shop = cls.env['account.analytic.account'].create({'name': 'Shop', 'plan_id': plan.id})
        cls.responsible = cls.env['res.users'].create({
            'name': 'Budget Owner', 'login': 'budget_owner',
            'group_ids': [Command.set(cls.env.ref('account.group_account_user').ids)]})
        cls.budget = cls.env['budget.budget'].create({
            'name': 'Alert Budget', 'date_from': date(cls.year, 1, 1), 'date_to': date(cls.year, 12, 31),
            'creating_user_id': cls.responsible.id, 'alert_threshold': 50,
            'budget_line': [Command.create({
                'general_budget_id': cls.position.id, 'planned_amount': 1000,
                'date_from': date(cls.year, 1, 1), 'date_to': date(cls.year, 12, 31)})]})
        cls.budget.action_approve()
        cls.line = cls.budget.budget_line

    def bill(self, amount, analytic=None, move_type='in_invoice', post=False):
        line = {'name': 'supplies', 'quantity': 1, 'price_unit': amount,
                'account_id': self.expense_account.id, 'tax_ids': False}
        if analytic:
            line['analytic_distribution'] = analytic
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.partner_a.id,
            'invoice_date': date(self.year, 3, 1), 'date': date(self.year, 3, 1),
            'invoice_line_ids': [Command.create(line)]})
        if post:
            move.action_post()
        return move

    def todos(self):
        return self.budget.activity_ids.filtered(lambda a: a.user_id == self.responsible)

    def test_alert_stages(self):
        """60% used: one activity and note; checking again adds nothing;
        over budget: a second alert; back under: alerted again later."""
        first = self.bill(600, post=True)
        self.assertEqual(self.line.alert_stage, 'threshold')
        self.assertEqual(len(self.todos()), 1)
        self.assertIn('Alert Supplies', self.budget.message_ids[0].body)
        self.budget._check_budget_alerts()
        self.assertEqual(len(self.todos()), 1)
        self.bill(450, post=True)
        self.assertEqual(self.line.alert_stage, 'over')
        self.assertEqual(len(self.todos()), 2)
        first.button_draft()
        self.budget.invalidate_recordset()
        self.budget.budget_line.invalidate_recordset()
        self.env['budget.budget']._cron_budget_alerts()
        self.assertEqual(self.line.alert_stage, 'none')

    def test_alerts_off(self):
        """Threshold 0 turns the alerts off; draft budgets are not checked."""
        self.budget.alert_threshold = 0
        self.bill(1500, post=True)
        self.env['budget.budget']._cron_budget_alerts()
        self.assertFalse(self.todos())
        self.assertEqual(self.line.alert_stage, 'none')

    def test_bill_warning(self):
        """A draft bill taking the line over its plan shows a warning; a
        smaller one or a refund does not; an analytic budget line counts
        only its share of the bill."""
        self.assertFalse(self.bill(400).budget_overrun_note)
        warning = self.bill(1200).budget_overrun_note
        self.assertIn('Alert Budget / Alert Supplies', warning)
        self.assertFalse(self.bill(1200, move_type='in_refund').budget_overrun_note)
        self.line.analytic_account_id = self.shop
        self.assertFalse(self.bill(1500, analytic={str(self.shop.id): 50}).budget_overrun_note)
        self.assertIn('(Shop)', self.bill(2500, analytic={str(self.shop.id): 50}).budget_overrun_note)
        self.assertFalse(self.bill(5000).budget_overrun_note)

    def test_block_posting(self):
        """With the company setting, an accountant cannot post an
        over-budget bill; an accounting manager can; without the setting
        everybody can."""
        accountant = self.env['res.users'].create({
            'name': 'Bill Accountant', 'login': 'bill_accountant',
            'group_ids': [Command.set(self.env.ref('account.group_account_user').ids)]})
        self.env.company.budget_block_bills = True
        over = self.bill(1500)
        with self.assertRaises(UserError):
            over.with_user(accountant).action_post()
        self.assertEqual(over.state, 'draft')
        self.bill(300).with_user(accountant).action_post()
        over.action_post()
        self.assertEqual(over.state, 'posted')
        self.env.company.budget_block_bills = False
        self.bill(1500).with_user(accountant).action_post()
