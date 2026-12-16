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
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestCashForecast(AccountingKitTestCommon):
    """Cash Forecast from today, 13 weeks: opening cash; open
    customer / vendor items by due date (open amount only); overdue items
    in the first period, an Overdue column or left out; coming recurring
    invoices and recurring entries paid from a cash account; planned
    movements repeated; closing = opening + net, chained; minimum cash
    notice; months; rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t = cls.today
        cls.bank = cls.kit_journal('bank')
        cls.bank_account = cls.bank.default_account_id
        cls.customer = cls.env['res.partner'].create({'name': 'Kit CFc Customer'})
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit CFc Vendor'})
        cls.expense = cls.kit_account('expense')
        cls.kit_entry(cls.t - timedelta(days=10), [(cls.bank_account, 10000, 0),
                                                   (cls.kit_account('equity'), 0, 10000)])
        cls.inv = cls.document('out_invoice', cls.customer, 1000, cls.t + timedelta(days=14), cls.tax_sale_a)
        cls.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=cls.inv.ids).create({
                'amount': 150, 'payment_date': cls.t, 'journal_id': cls.bank.id})._create_payments()
        cls.document('in_invoice', cls.vendor, 400, cls.t + timedelta(days=3))
        cls.document('out_invoice', cls.customer, 200, cls.t - timedelta(days=5))
        recurring = cls.env['account.recurring.invoice'].create({
            'move_type': 'out_invoice', 'partner_id': cls.customer.id, 'interval_type': 'months',
            'date_start': cls.t + timedelta(days=7),
            'line_ids': [Command.create({'name': 'Support', 'quantity': 1, 'price_unit': 100})]})
        recurring.action_start()
        cls.env['account.recurring.payments'].create({
            'name': 'Kit CFc Cleaning', 'debit_account': cls.expense.id, 'credit_account': cls.bank_account.id,
            'journal_id': cls.kit_journal('general').id, 'date': cls.t + timedelta(days=3),
            'recurring_period': 'months', 'recurring_interval': 1, 'amount': 50, 'state': 'running',
            'pay_time': 'pay_now'})
        Plan = cls.env['account.cash.plan.line']
        Plan.create({'name': 'Rent', 'date': cls.t + timedelta(days=10), 'amount': -500,
                     'frequency': 'monthly', 'occurrences': 3})
        Plan.create({'name': 'Grant', 'date': cls.t + timedelta(days=60), 'amount': 2000})

    @classmethod
    def document(cls, move_type, partner, amount, due, tax=None):
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': min(due, cls.today),
            'invoice_date_due': due, 'invoice_payment_term_id': False,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids if tax else [])]})]})
        move.action_post()
        return move

    def forecast(self, **options):
        report = self.dyn('cash_forecast').get_report(dict(
            {'date_preset': 'custom', 'date_to': str(self.t), 'unfold_all': True}, **options))
        return report, self.by_id(report)

    def test_forecast_rows_and_chain(self):
        """Weeks: the part-paid invoice (1150 - 150) in week 3, the bill in
        week 1, the overdue invoice in week 1, 3 recurring invoices and 3
        recurring entries, rent 3 times, the grant; closings chained."""
        report, lines = self.forecast()
        self.assertEqual(len(report['columns']), 14)
        self.assertEqual(report['columns'][0]['name'][:8], 'Week of ')
        invoices = lines['invoices_in']['columns']
        self.assertAmount(invoices[0], 200)
        self.assertAmount(invoices[2], 1000)
        self.assertAmount(lines['bills_out']['columns'][0], -400)
        self.assertAmount(lines['recurring_in']['columns'][-1], 300)
        self.assertAmount(lines['recurring_out']['columns'][-1], -150)
        self.assertAmount(lines['planned_out']['columns'][-1], -1500)
        self.assertAmount(lines['planned_in']['columns'][-1], 2000)
        self.assertAmount(lines['total_in']['columns'][-1], 3500)
        self.assertAmount(lines['total_out']['columns'][-1], -2050)
        self.assertAmount(lines['opening']['columns'][0], 10000)
        self.assertAmount(lines['closing']['columns'][-1], 11450)
        opening, net, closing = (lines[k]['columns'] for k in ('opening', 'net', 'closing'))
        for index in range(13):
            self.assertAmount(opening[index] + net[index], closing[index])
            if index:
                self.assertAmount(opening[index], closing[index - 1])
        partner_row = 'partner_invoices_%s' % self.customer.id
        self.assertAmount(lines[partner_row]['columns'][-1], 1200)
        self.assertFalse(report['notice'])
        action = self.dyn('cash_forecast').action_open_line({'date_to': str(self.t)}, partner_row)
        items = self.env['account.move.line'].search(action['domain'])
        self.assertAmount(sum(items.mapped('amount_residual')), 1200)
        recurring = self.env['account.recurring.invoice'].search([('partner_id', '=', self.customer.id)])
        row = next(l for l in report['lines'] if l.get('parent_id') == 'recurring_in')
        self.assertEqual(row['id'], 'rec_invoice_%s' % recurring.id)
        action = self.dyn('cash_forecast').action_open_line({'date_to': str(self.t)}, row['id'])
        self.assertEqual((action['res_model'], action['res_id']), ('account.recurring.invoice', recurring.id))

    def test_overdue_modes(self):
        """Overdue items: own column, or left out."""
        report, lines = self.forecast(overdue='column')
        self.assertEqual(report['columns'][0]['name'], 'Overdue')
        self.assertEqual(len(report['columns']), 15)
        self.assertAmount(lines['invoices_in']['columns'][0], 200)
        self.assertAmount(lines['invoices_in']['columns'][1], 0)
        _report, lines = self.forecast(overdue='exclude')
        self.assertAmount(lines['invoices_in']['columns'][-1], 1000)
        self.assertAmount(lines['closing']['columns'][-1], 11250)

    def test_minimum_cash_and_months(self):
        """The first period below the minimum cash is named; months as
        columns; payments not yet on a statement as cash."""
        report, _lines = self.forecast(minimum_cash=11000)
        self.assertIn('Cash goes below', report['notice'])
        self.assertIn(report['columns'][0]['name'], report['notice'])
        report, lines = self.forecast(period_type='month', period_count=4)
        self.assertEqual(len(report['columns']), 5)
        self.assertAmount(lines['invoices_in']['columns'][0] + lines['invoices_in']['columns'][1], 1200)
        _report, lines = self.forecast(outstanding_as_cash=True)
        self.assertAmount(lines['opening']['columns'][0], 10150)

    def test_planned_dates_and_rights(self):
        """A planned movement repeats on its dates; accountants manage
        planned movements, read-only users only read them and see the
        forecast."""
        rent = self.env['account.cash.plan.line'].search([('name', '=', 'Rent')])
        self.assertEqual(rent._dates(), [self.t + timedelta(days=10) + relativedelta(months=n) for n in range(3)])
        accountant = new_test_user(self.env, login='kit_cfc_acc', groups='account.group_account_user,base.group_user',
                                   company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        reader = new_test_user(self.env, login='kit_cfc_ro', groups='account.group_account_readonly,base.group_user',
                               company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        self.env['account.cash.plan.line'].with_user(accountant).create(
            {'name': 'Tax', 'date': self.t + timedelta(days=20), 'amount': -100})
        with self.assertRaises(AccessError):
            self.env['account.cash.plan.line'].with_user(reader).create(
                {'name': 'No', 'date': self.t, 'amount': -1})
        lines = self.by_id(self.env['account.dynamic.report.cash_forecast'].with_user(reader).with_context(
            allowed_company_ids=self.company.ids).get_report({'date_preset': 'custom', 'date_to': str(self.t)}))
        self.assertAmount(lines['planned_out']['columns'][-1], -1600)
