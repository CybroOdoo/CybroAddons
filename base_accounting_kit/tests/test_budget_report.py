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
"""Budget Performance report: planned in the period, actuals,
variance and share used per position and per revenue / expense group,
comparison, analytic filter, budget scope, drill-down and exports."""
from datetime import date

from odoo import Command
from odoo.tests import tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestBudgetReport(AccountingKitTestCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.expense = cls.kit_account('expense')
        cls.income = cls.kit_account('income')
        cls.cash = cls.kit_account('asset_current')
        cls.rent = cls.env['account.budget.post'].create({
            'name': 'Report Rent', 'position_type': 'expense',
            'account_ids': [Command.set(cls.expense.ids)], 'company_id': cls.company.id})
        cls.sales = cls.env['account.budget.post'].create({
            'name': 'Report Sales', 'position_type': 'revenue',
            'account_ids': [Command.set(cls.income.ids)], 'company_id': cls.company.id})
        plan = cls.env['account.analytic.plan'].create({'name': 'Report Plan'})
        cls.north = cls.env['account.analytic.account'].create({'name': 'North', 'plan_id': plan.id})
        cls.south = cls.env['account.analytic.account'].create({'name': 'South', 'plan_id': plan.id})
        y = cls.year
        cls.budget = cls.env['budget.budget'].create({
            'name': 'Report Budget', 'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31),
            'company_id': cls.company.id,
            'budget_line': [
                Command.create({'general_budget_id': cls.rent.id, 'analytic_account_id': cls.north.id,
                                'planned_amount': 3650, 'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31)}),
                Command.create({'general_budget_id': cls.rent.id, 'analytic_account_id': cls.south.id,
                                'planned_amount': 1000, 'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31),
                                'phasing_method': 'date', 'phasing_date': date(y, 2, 15)}),
                Command.create({'general_budget_id': cls.sales.id, 'planned_amount': 12000,
                                'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31)}),
            ]})
        cls.budget.action_approve()
        cls.draft = cls.env['budget.budget'].create({
            'name': 'Report Draft', 'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31),
            'company_id': cls.company.id,
            'budget_line': [Command.create({'general_budget_id': cls.rent.id, 'planned_amount': 99,
                                            'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31)})]})
        cls.entry(date(y, 1, 10), cls.expense, 500, {str(cls.north.id): 100})
        cls.entry(date(y, 2, 10), cls.expense, 300, {str(cls.south.id): 100})
        cls.entry(date(y, 1, 20), cls.income, -1500)
        cls.entry(date(y - 1, 6, 1), cls.expense, 700, {str(cls.north.id): 100})

    @classmethod
    def entry(cls, day, account, amount, analytic=None):
        """Posted entry: ``amount`` debit (negative: credit) on ``account``."""
        line = {'account_id': account.id, 'name': 'report', 'debit': max(amount, 0), 'credit': max(-amount, 0)}
        if analytic:
            line['analytic_distribution'] = analytic
        move = cls.env['account.move'].create({
            'move_type': 'entry', 'date': day, 'journal_id': cls.kit_journal('general').id,
            'line_ids': [Command.create(line), Command.create({
                'account_id': cls.cash.id, 'name': 'report', 'debit': max(-amount, 0), 'credit': max(amount, 0)})]})
        move.action_post()
        return move

    def report(self, **options):
        return self.by_id(self.dyn('budget').get_report(options))

    def test_figures(self):
        """Year: planned of the year, posted actuals, variance, share used;
        revenue and expense totals; drafts left out by default."""
        lines = self.report(date_preset='this_year')
        b = self.budget.id
        self.assertIn('budget_%s' % b, lines)
        self.assertNotIn('budget_%s' % self.draft.id, lines)
        rent = lines['position_%s_%s' % (b, self.rent.id)]['columns']
        self.assertEqual([round(x, 2) for x in rent[:3]], [4650, 800, 3850])
        self.assertEqual(rent[3], '17 %')
        sales = lines['position_%s_%s' % (b, self.sales.id)]['columns']
        self.assertEqual([round(x, 2) for x in sales[:3]], [12000, 1500, -10500])
        self.assertEqual([round(x, 2) for x in lines['total_%s_expense' % b]['columns'][:2]], [4650, 800])
        self.assertEqual([round(x, 2) for x in lines['total_%s_revenue' % b]['columns'][:2]], [12000, 1500])
        self.assertTrue(lines['position_%s_%s' % (b, self.rent.id)]['unfoldable'])
        drafts = self.report(date_preset='this_year', budget_scope='all')
        self.assertIn('budget_%s' % self.draft.id, drafts)

    def test_period_and_comparison(self):
        """January: planned by days, the line due in February not planned
        yet; comparison adds planned and actual of the earlier period."""
        y = self.year
        jan = self.report(date_preset='custom', date_from='%s-01-01' % y, date_to='%s-01-31' % y,
                          comparison={'periods': 1})
        days = (date(y, 12, 31) - date(y, 1, 1)).days + 1
        rent = jan['position_%s_%s' % (self.budget.id, self.rent.id)]['columns']
        self.assertAlmostEqual(rent[0], round(3650 * 31 / days, 2))
        self.assertAlmostEqual(rent[1], 500)
        self.assertEqual(len(rent), 6)
        self.assertEqual(rent[4:], [0.0, 0.0])
        report = self.dyn('budget').get_report({'date_preset': 'this_year', 'comparison': {'periods': 1}})
        self.assertEqual([c['name'] for c in report['columns']][:4], ['Planned', 'Actual', 'Variance', 'Used'])
        self.assertTrue(report['columns'][4]['name'].startswith('Planned '))

    def test_unfold_analytic_filter_and_drill(self):
        """A position unfolds into its lines; the analytic filter keeps the
        lines of the chosen accounts; clicks open the budget and the
        journal items of the period."""
        b, report = self.budget.id, self.dyn('budget')
        children = report.get_lines({'date_preset': 'this_year'}, 'position_%s_%s' % (b, self.rent.id))
        self.assertEqual(len(children), 2)
        self.assertEqual(sorted(round(c['columns'][1], 2) for c in children), [300, 500])
        self.assertEqual(sorted(c['name'] for c in children), ['North', 'South'])
        north = self.report(date_preset='this_year', analytic_ids=[self.north.id])
        self.assertNotIn('position_%s_%s' % (b, self.sales.id), north)
        self.assertEqual(round(north['position_%s_%s' % (b, self.rent.id)]['columns'][1], 2), 500)
        action = report.action_open_line({'date_preset': 'this_year'}, 'budget_%s' % b)
        self.assertEqual((action['res_model'], action['res_id']), ('budget.budget', b))
        action = report.action_open_line({'date_preset': 'this_year'}, 'position_%s_%s' % (b, self.rent.id))
        self.assertEqual(action['res_model'], 'account.move.line')
        moves = self.env['account.move.line'].search(action['domain'])
        self.assertEqual(round(sum(moves.mapped('balance')), 2), 800)

    def test_exports(self):
        """PDF, Excel and CSV are built from the same lines."""
        html = self.pdf_html('budget', {'date_preset': 'this_year'})
        self.assertIn('Budget Performance', html)
        self.assertIn('Report Rent', html)
        values = self.sheet_values(self.xlsx_sheet('budget', {'date_preset': 'this_year'}))
        self.assertIn('Report Sales', values)
        self.assertIn(12000, values)
