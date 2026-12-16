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
from odoo import Command
from odoo.tests import tagged

from odoo.addons.base_accounting_kit.models.dynamic_report import PAGE_ROWS

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestLargeReports(AccountingKitTestCommon):
    """"Unfold all" computes every unfolded line in one pass with
    the same rows as unfolding them one by one; the number of queries does
    not grow with the number of accounts; long lines show by pages on the
    screen, the exports keep every row."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.y = cls.year - 1
        cls.bank_account = cls.kit_journal('bank').default_account_id
        cls.customer = cls.env['res.partner'].create({'name': 'Kit LR Customer'})
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit LR Vendor'})
        for move_type, partner, tax, day in (
                ('out_invoice', cls.customer, cls.tax_sale_a, cls.ymd(2, 3, 1)),
                ('out_invoice', cls.customer, cls.tax_sale_a, cls.ymd(5, 9, 1)),
                ('in_invoice', cls.vendor, cls.tax_purchase_a, cls.ymd(3, 4, 1))):
            move = cls.env['account.move'].create({
                'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day,
                'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 500,
                                                     'tax_ids': [Command.set(tax.ids)]})]})
            move.action_post()
        cls.kit_entry(cls.ymd(4, 1, 1), [(cls.bank_account, 900, 0), (cls.kit_account('equity'), 0, 900)])

    def options(self, **extra):
        return dict({'date_preset': 'custom', 'date_from': '%s-01-01' % self.y,
                     'date_to': '%s-12-31' % self.y}, **extra)

    def assertSameAsOneByOne(self, name, **extra):
        report = self.dyn(name).with_context(kit_all_rows=True)
        options = self.options(**extra)
        full = report.get_report(dict(options, unfold_all=True))['lines']
        parents = [line for line in full if line.get('unfolded')]
        self.assertTrue(parents, name)
        for parent in parents:
            batch = [line for line in full if line.get('parent_id') == parent['id']]
            single = report.get_lines(options, parent['id'])
            self.assertEqual([(l['id'], l['columns']) for l in batch],
                             [(l['id'], l['columns']) for l in single], '%s %s' % (name, parent['id']))

    def test_unfold_all_same_rows(self):
        """Every report gives the same rows under each line, unfolded all
        at once or one by one."""
        self.assertSameAsOneByOne('trial_balance')
        self.assertSameAsOneByOne('general_ledger')
        self.assertSameAsOneByOne('general_ledger', initial_balance=False, sortby='sort_journal_partner')
        self.assertSameAsOneByOne('partner_ledger', result_selection='customer_supplier')
        self.assertSameAsOneByOne('day_book')
        self.assertSameAsOneByOne('aged', account_type='both')
        self.assertSameAsOneByOne('financial', account_report_id=self.env.ref(
            'base_accounting_kit.account_financial_report_profitandloss0').id)
        self.assertSameAsOneByOne('cash_flow')
        self.assertSameAsOneByOne('bank_book', account_ids=self.bank_account.ids)

    def test_queries_do_not_grow(self):
        """Unfold all on the General Ledger: the same number of queries with
        a few accounts or many more."""
        report = self.dyn('general_ledger').with_context(kit_all_rows=True)

        def count():
            report.get_report(self.options(unfold_all=True))  # warm the caches
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            report.get_report(self.options(unfold_all=True))
            return self.env.cr.sql_log_count - before
        few = count()
        for index in range(12):
            account = self.env['account.account'].create({
                'code': 'KITLR%02d' % index, 'name': 'Kit LR %s' % index, 'account_type': 'expense',
                'company_ids': [Command.set(self.company.ids)]})
            self.kit_entry(self.ymd(6, 1, 1), [(account, 10, 0), (self.bank_account, 0, 10)])
        self.assertEqual(count(), few)

    def test_pages_on_screen(self):
        """150 items under an account: the screen shows 100 and "Show 50
        more"; that row loads the rest; the exports have all 150."""
        expense = self.env['account.account'].create({
            'code': 'KITLRBIG', 'name': 'Kit LR Big', 'account_type': 'expense',
            'company_ids': [Command.set(self.company.ids)]})
        self.kit_entry(self.ymd(7, 1, 1), [(expense, 1, 0)] * 150 + [(self.bank_account, 0, 150)])
        line_id = 'account_%s' % expense.id
        options = self.options(initial_balance=False)
        report = self.dyn('general_ledger')
        rows = [l for l in report.get_report(dict(options, unfolded=[line_id]))['lines']
                if l.get('parent_id') == line_id]
        self.assertEqual(len(rows), PAGE_ROWS + 1)
        more = rows[-1]
        self.assertEqual(more['class'], 'more')
        self.assertEqual(more['name'], 'Show 50 more (50 left)')
        rest = report.get_lines(options, more['id'])
        self.assertEqual(len(rest), 50)
        self.assertNotIn('more', [l.get('class') for l in rest])
        self.assertEqual(len(report.get_lines(options, line_id)), PAGE_ROWS + 1)
        table = report._export_table(dict(options, unfolded=[line_id]))[1]
        self.assertEqual(sum(1 for row in table['rows'] if str(row['cells'][0]).startswith('%s-' % self.y)
                             and row['indent']), 150)
        searched = report.get_report(dict(options, unfolded=[line_id], search='kit test'))['lines']
        self.assertEqual(len([l for l in searched if l.get('parent_id') == line_id]), 150)
