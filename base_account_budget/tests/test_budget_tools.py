# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Budget tools: split lines into months or quarters, copy a
budget to the next period."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBudgetTools(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.position = cls.env['account.budget.post'].create({
            'name': 'Tools Rent', 'account_ids': [Command.set(cls.company_data['default_account_expense'].ids)]})
        cls.budget = cls.env['budget.budget'].create({
            'name': 'Tools 2027', 'date_from': date(2027, 1, 1), 'date_to': date(2027, 12, 31),
            'budget_line': [
                Command.create({'general_budget_id': cls.position.id, 'planned_amount': 1000,
                                'date_from': date(2027, 1, 1), 'date_to': date(2027, 12, 31)}),
                Command.create({'general_budget_id': cls.position.id, 'planned_amount': 280,
                                'date_from': date(2027, 2, 1), 'date_to': date(2027, 2, 28)}),
                Command.create({'general_budget_id': cls.position.id, 'planned_amount': 50,
                                'date_from': date(2027, 1, 1), 'date_to': date(2027, 12, 31),
                                'phasing_method': 'date', 'phasing_date': date(2027, 6, 30)}),
            ]})

    def split(self, size, lines=None):
        wizard = self.env['budget.line.split'].with_context(default_budget_id=self.budget.id).create({
            'period_size': size})
        if lines is not None:
            wizard.split_line_ids = lines
        return wizard

    def test_split_months(self):
        """A year line becomes 12 monthly lines adding up to the planned
        amount (shared by days); a one-month line stays; "At a date" lines
        are not offered."""
        lines = self.budget.budget_line
        year_line = lines.filtered(lambda l: l.planned_amount == 1000)
        wizard = self.split('month')
        self.assertNotIn(lines.filtered(lambda l: l.phasing_method == 'date'), wizard.split_line_ids)
        wizard.action_cut_lines()
        months = self.budget.budget_line.filtered(lambda l: l.planned_amount < 280 and l.phasing_method == 'even')
        self.assertFalse(year_line.exists())
        self.assertEqual(len(months), 12)
        self.assertAlmostEqual(sum(months.mapped('planned_amount')), 1000)
        jan = months.filtered(lambda l: l.date_from == date(2027, 1, 1))
        self.assertEqual(jan.date_to, date(2027, 1, 31))
        self.assertAlmostEqual(jan.planned_amount, round(1000 * 31 / 365, 2))
        self.assertEqual(len(self.budget.budget_line.filtered(lambda l: l.planned_amount == 280)), 1)

    def test_split_quarters_and_refusals(self):
        """Quarters follow the calendar; dated lines and budgets past draft
        are refused."""
        self.split('quarter', self.budget.budget_line.filtered(lambda l: l.planned_amount == 1000)).action_cut_lines()
        quarters = self.budget.budget_line.filtered(lambda l: l.date_to.month in (3, 6, 9, 12) and l.planned_amount != 50)
        self.assertEqual(sorted((q.date_from, q.date_to) for q in quarters), [
            (date(2027, 1, 1), date(2027, 3, 31)), (date(2027, 4, 1), date(2027, 6, 30)),
            (date(2027, 7, 1), date(2027, 9, 30)), (date(2027, 10, 1), date(2027, 12, 31))])
        self.assertAlmostEqual(sum(quarters.mapped('planned_amount')), 1000)
        dated = self.budget.budget_line.filtered(lambda l: l.phasing_method == 'date')
        with self.assertRaises(UserError):
            self.split('month', dated).action_cut_lines()
        self.budget.action_approve()
        with self.assertRaises(UserError):
            self.split('month', self.budget.budget_line.filtered(lambda l: l.phasing_method == 'even')[:1]).action_cut_lines()

    def test_copy_to_next_period(self):
        """The copy starts the day after, keeps the length, moves lines by
        whole months (month ends stay month ends, February 28 -> 29 in a
        leap year) and applies the change in percent."""
        wizard = Form(self.env['budget.copy.period'].with_context(default_source_budget_id=self.budget.id))
        self.assertEqual(wizard.date_from, date(2028, 1, 1))
        self.assertEqual(wizard.date_to, date(2028, 12, 31))
        self.assertEqual(wizard.name, 'Tools 2028')
        self.assertEqual(self.env['budget.copy.period']._next_name('Marketing plan', 2027, 2028), 'Marketing plan 2028')
        wizard.change_percent = 10
        action = wizard.save().action_create_copy()
        copy = self.env['budget.budget'].browse(action['res_id'])
        self.assertEqual((copy.state, copy.date_from, copy.date_to), ('draft', date(2028, 1, 1), date(2028, 12, 31)))
        lines = copy.budget_line
        year = lines.filtered(lambda l: l.phasing_method == 'even' and l.date_from.month == 1)
        february = lines.filtered(lambda l: l.date_from.month == 2)
        dated = lines.filtered(lambda l: l.phasing_method == 'date')
        self.assertAlmostEqual(year.planned_amount, 1100)
        self.assertEqual((february.date_from, february.date_to), (date(2028, 2, 1), date(2028, 2, 29)))
        self.assertAlmostEqual(february.planned_amount, 308)
        self.assertEqual((dated.phasing_method, dated.phasing_date), ('date', date(2028, 6, 30)))
        self.assertEqual(self.budget.state, 'draft')

    def test_copy_refusals(self):
        """A start day other than the source's, or a cut below zero, is
        refused."""
        wizard = self.env['budget.copy.period'].with_context(default_source_budget_id=self.budget.id).create({})
        wizard.date_from = date(2028, 1, 15)
        with self.assertRaises(UserError):
            wizard.action_create_copy()
        wizard.write({'date_from': date(2028, 1, 1), 'change_percent': -150})
        with self.assertRaises(UserError):
            wizard.action_create_copy()

    def test_budgets_menu(self):
        """Budgets has its own menu in the Accounting bar, after Customers
        and Vendors (with the accounting kit: right after Follow-up, before
        Accounting); Budgets and Budget Analysis for accountants, Budgetary
        Positions for managers; each entry opens its list."""
        root = self.env.ref('base_account_budget.menu_budget_root')
        self.assertEqual(root.parent_id, self.env.ref('account.menu_finance'))
        self.assertGreater(root.sequence, self.env.ref('account.menu_finance_payables').sequence)
        entries = {
            'base_account_budget.menu_act_budget_view': 'budget.budget',
            'base_account_budget.menu_act_crossovered_budget_lines_view': 'budget.lines',
            'base_account_budget.menu_budget_post_form': 'account.budget.post',
        }
        for xmlid, model in entries.items():
            menu = self.env.ref(xmlid)
            self.assertEqual(menu.parent_id, root, xmlid)
            self.assertEqual(menu.action.res_model, model, xmlid)
            self.env[model].search([], limit=1)
        manager_menu = self.env.ref('base_account_budget.menu_budget_post_form')
        self.assertEqual(manager_menu.group_ids, self.env.ref('account.group_account_manager'))
