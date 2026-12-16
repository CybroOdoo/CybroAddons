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
"""Budgets: actuals from posted entries, positive amounts for
costs and income, planned to date, variance and over budget, checks,
states, access and the 20.0.2.0.0 migration."""
import importlib.util
import os
from datetime import date

import psycopg2

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBudget(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.expense_account = cls.company_data['default_account_expense']
        cls.revenue_account = cls.company_data['default_account_revenue']
        cls.other_account = cls.company_data['default_account_assets']
        cls.year = date.today().year
        cls.rent = cls.env['account.budget.post'].create({
            'name': 'Budget Rent', 'position_type': 'expense',
            'account_ids': [Command.set(cls.expense_account.ids)]})
        cls.sales = cls.env['account.budget.post'].create({
            'name': 'Budget Sales', 'position_type': 'revenue',
            'account_ids': [Command.set(cls.revenue_account.ids)]})
        plan = cls.env['account.analytic.plan'].create({'name': 'Budget Plan'})
        cls.dept_a = cls.env['account.analytic.account'].create({'name': 'Dept A', 'plan_id': plan.id})
        cls.dept_b = cls.env['account.analytic.account'].create({'name': 'Dept B', 'plan_id': plan.id})

    def day(self, month, day=1):
        return date(self.year, month, day)

    def entry(self, day, account, debit, credit, analytic=None, post=True):
        line = {'account_id': account.id, 'debit': debit, 'credit': credit, 'name': 'budget test'}
        if analytic:
            line['analytic_distribution'] = analytic
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': day,
            'line_ids': [Command.create(line), Command.create({
                'account_id': self.other_account.id, 'debit': credit, 'credit': debit, 'name': 'budget test'})]})
        if post:
            move.action_post()
        return move

    def budget(self, lines, **vals):
        return self.env['budget.budget'].create(dict({
            'name': 'Budget %s' % self.year, 'date_from': self.day(1), 'date_to': self.day(12, 31),
            'budget_line': [Command.create(dict({'date_from': self.day(1), 'date_to': self.day(12, 31)}, **line))
                            for line in lines]}, **vals))

    # ------------------------------------------------------------------
    def test_actuals_without_analytic(self):
        """Expense actual = posted debit balance, revenue actual = posted
        credit balance, both positive; drafts and entries outside the line
        period do not count."""
        self.entry(self.day(3), self.expense_account, 400, 0)
        self.entry(self.day(4), self.expense_account, 0, 50)
        self.entry(self.day(5), self.expense_account, 999, 0, post=False)
        self.entry(date(self.year - 1, 12, 31), self.expense_account, 777, 0)
        self.entry(self.day(6), self.revenue_account, 0, 1200)
        budget = self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 1000},
                              {'general_budget_id': self.sales.id, 'planned_amount': 5000}])
        rent, sales = budget.budget_line
        self.assertAlmostEqual(rent.actual_amount, 350)
        self.assertAlmostEqual(sales.actual_amount, 1200)
        self.assertAlmostEqual(budget.actual_total, 1550)
        self.assertAlmostEqual(budget.planned_total, 6000)

    def test_actuals_with_analytic(self):
        """With an analytic account, only its share of the posted entries
        counts (distribution percentage applied)."""
        self.entry(self.day(3), self.expense_account, 1000, 0, {str(self.dept_a.id): 60, str(self.dept_b.id): 40})
        self.entry(self.day(4), self.expense_account, 200, 0)
        budget = self.budget([
            {'general_budget_id': self.rent.id, 'analytic_account_id': self.dept_a.id, 'planned_amount': 500},
            {'general_budget_id': self.rent.id, 'analytic_account_id': self.dept_b.id, 'planned_amount': 500},
            {'general_budget_id': self.rent.id, 'planned_amount': 2000}])
        dept_a, dept_b, whole = budget.budget_line
        self.assertAlmostEqual(dept_a.actual_amount, 600)
        self.assertAlmostEqual(dept_b.actual_amount, 400)
        self.assertAlmostEqual(whole.actual_amount, 1200)
        action = dept_a.action_open_journal_items()
        self.assertIn(('analytic_distribution', 'in', [self.dept_a.id]), action['domain'])

    def test_planned_to_date_and_variance(self):
        """Spread evenly: share of the days elapsed; At a date: all on the
        due date; variance, share used and over budget."""
        budget = self.budget([
            {'general_budget_id': self.rent.id, 'planned_amount': 3650,
             'date_from': self.day(1), 'date_to': self.day(12, 31)},
            {'general_budget_id': self.rent.id, 'planned_amount': 900, 'phasing_method': 'date',
             'phasing_date': self.day(7)}])
        even, at_date = budget.budget_line
        days = (self.day(12, 31) - self.day(1)).days + 1
        mid = budget.budget_line.with_context(budget_as_of=self.day(2, 10))
        self.assertAlmostEqual(mid[0].planned_to_date, round(3650 * 41 / days, 2))
        self.assertEqual(mid[1].planned_to_date, 0)
        late = budget.budget_line.with_context(budget_as_of=self.day(7))
        self.assertEqual(late[1].planned_to_date, 900)
        self.assertEqual(budget.budget_line.with_context(budget_as_of=date(self.year - 1, 6, 1))[0].planned_to_date, 0)
        self.assertEqual(budget.budget_line.with_context(budget_as_of=date(self.year + 1, 1, 1))[0].planned_to_date, 3650)
        self.entry(self.day(1, 15), self.expense_account, 4000, 0)
        budget.invalidate_recordset()
        self.assertTrue(even.overspent and budget.overspent)
        self.assertAlmostEqual(even.progress, 4000 / 3650 * 100)
        year_end = even.with_context(budget_as_of=self.day(12, 31))
        self.assertAlmostEqual(year_end.variance_amount, -350)

    def test_planned_between(self):
        """Planned amount of a window: by days when spread evenly, all or
        nothing for a line due at a date."""
        budget = self.budget([
            {'general_budget_id': self.rent.id, 'planned_amount': 3650},
            {'general_budget_id': self.rent.id, 'planned_amount': 900, 'phasing_method': 'date',
             'phasing_date': self.day(7)}])
        even, at_date = budget.budget_line
        days = (self.day(12, 31) - self.day(1)).days + 1
        self.assertAlmostEqual(even._planned_between(self.day(1), self.day(1, 31)), round(3650 * 31 / days, 2))
        self.assertEqual(even._planned_between(date(self.year - 1, 1, 1), date(self.year - 1, 12, 31)), 0)
        self.assertEqual(even._planned_between(date(self.year - 1, 1, 1), date(self.year + 1, 12, 31)), 3650)
        self.assertEqual(at_date._planned_between(self.day(6), self.day(7, 31)), 900)
        self.assertEqual(at_date._planned_between(self.day(8), self.day(12, 31)), 0)

    def test_revenue_never_overspent(self):
        """More income than planned is not "over budget"."""
        self.entry(self.day(2), self.revenue_account, 0, 9000)
        budget = self.budget([{'general_budget_id': self.sales.id, 'planned_amount': 1000}])
        self.assertAlmostEqual(budget.budget_line.progress, 900)
        self.assertAlmostEqual(budget.budget_line.with_context(budget_as_of=self.day(12, 31)).variance_amount, 8000)
        self.assertFalse(budget.budget_line.overspent)
        self.assertFalse(budget.overspent)

    def test_period_actuals(self):
        """``budget_period`` in the context limits the actuals (used by the
        Budget vs Actual report)."""
        self.entry(self.day(2), self.expense_account, 100, 0)
        self.entry(self.day(8), self.expense_account, 300, 0)
        line = self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 1000}]).budget_line
        self.assertAlmostEqual(line.with_context(budget_period=(self.day(7), self.day(9))).actual_amount, 300)

    @mute_logger('odoo.sql_db')
    def test_checks(self):
        """Dates in order, lines inside the budget period, no negative
        planned amount, positions with accounts and of the same company."""
        with self.assertRaises(ValidationError):
            self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 10,
                          'date_from': date(self.year - 1, 12, 1), 'date_to': self.day(1, 31)}])
        with self.assertRaises(psycopg2.IntegrityError), self.cr.savepoint():
            self.budget([{'general_budget_id': self.rent.id, 'planned_amount': -10}])
            self.env.flush_all()
        with self.assertRaises(psycopg2.IntegrityError), self.cr.savepoint():
            self.budget([], date_from=self.day(6), date_to=self.day(5))
            self.env.flush_all()
        with self.assertRaises(ValidationError):
            self.env['account.budget.post'].create({'name': 'Empty'})
        other = self.setup_other_company()['company']
        foreign = self.env['account.budget.post'].create({
            'name': 'Other company', 'company_id': other.id,
            'account_ids': [Command.set(self.expense_account.ids)]})
        with self.assertRaises(ValidationError):
            self.budget([{'general_budget_id': foreign.id, 'planned_amount': 10}])

    def test_states(self):
        """Draft -> Approved -> Closed; Cancel from draft or approved, back
        to draft from cancelled; no approval without lines."""
        empty = self.budget([])
        with self.assertRaises(UserError):
            empty.action_approve()
        budget = self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 10}])
        budget.action_approve()
        self.assertEqual(budget.state, 'approved')
        with self.assertRaises(UserError):
            budget.action_reset_to_draft()
        budget.action_close()
        self.assertEqual(budget.state, 'closed')
        with self.assertRaises(UserError):
            budget.action_cancel()
        other = self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 10}])
        other.action_cancel()
        other.action_reset_to_draft()
        self.assertEqual(other.state, 'draft')

    def test_access(self):
        """Accountants manage budgets; read-only accountants read them; other
        internal users have no access."""
        budget = self.budget([{'general_budget_id': self.rent.id, 'planned_amount': 10}])
        employee = self.env['res.users'].create({
            'name': 'Budget Employee', 'login': 'budget_employee',
            'group_ids': [Command.set(self.env.ref('base.group_user').ids)]})
        with self.assertRaises(AccessError):
            budget.with_user(employee).read(['name'])
        with self.assertRaises(AccessError):
            budget.budget_line.with_user(employee).read(['planned_amount'])
        reader = self.env['res.users'].create({
            'name': 'Budget Reader', 'login': 'budget_reader',
            'group_ids': [Command.set(self.env.ref('account.group_account_readonly').ids)]})
        self.assertEqual(budget.with_user(reader).name, budget.name)
        with self.assertRaises(AccessError):
            budget.with_user(reader).write({'name': 'x'})

    def test_migration(self):
        """20.0.2.0.0: old states mapped, negative planned amounts positive,
        position type from the accounts."""
        budget = self.budget([{'general_budget_id': self.sales.id, 'planned_amount': 10}])
        position = self.env['account.budget.post'].create({
            'name': 'Old income', 'account_ids': [Command.set(self.revenue_account.ids)]})
        self.assertEqual(position.position_type, 'expense')
        self.env.flush_all()
        for name in ("budget_lines__planned_not_negative", "budget_lines_planned_not_negative"):
            self.cr.execute("ALTER TABLE budget_lines DROP CONSTRAINT IF EXISTS %s" % name)
        self.cr.execute("UPDATE budget_budget SET state = 'validate' WHERE id = %s", (budget.id,))
        self.cr.execute("UPDATE budget_lines SET planned_amount = -10 WHERE budget_id = %s", (budget.id,))
        path = os.path.join(os.path.dirname(__file__), '..', 'migrations', '20.0.2.0.0', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('budget_post_migrate', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        counts = module.migrate_budget_data(self.env)
        self.assertEqual(counts['approved'], 1)
        self.assertEqual(budget.state, 'approved')
        self.assertEqual(budget.budget_line.planned_amount, 10)
        self.assertEqual(position.position_type, 'revenue')
