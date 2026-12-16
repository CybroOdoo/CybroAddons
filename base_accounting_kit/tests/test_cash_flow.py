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

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestCashFlow(AccountingKitTestCommon):
    """Cash Flow Statement from the cash accounts' movements:
    opening + net change = closing; a customer payment through the
    outstanding receipts account lands on the receivable (operating); a
    loan is financing, an asset purchase investing; transfers between
    banks count zero; core cash flow tags override the account type;
    "Show what was paid" splits receipts over the invoice lines; payments
    not yet on a statement as cash; comparison and month columns."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.y = cls.year - 1
        cls.bank = cls.kit_journal('bank')
        cls.bank_account = cls.bank.default_account_id
        cls.bank2 = cls.env['account.journal'].create({'name': 'Kit CF Bank 2', 'type': 'bank', 'code': 'KCF2'})
        cls.outstanding = cls.env['account.account'].create({
            'code': 'KITCFOUT', 'name': 'Kit CF Outstanding Receipts', 'account_type': 'asset_current',
            'reconcile': True, 'company_ids': [Command.set(cls.company.ids)]})
        cls.bank.inbound_payment_method_line_ids[:1].payment_account_id = cls.outstanding
        cls.loan = cls.kit_account('liability_non_current')
        cls.fixed = cls.kit_account('asset_fixed')
        cls.expense = cls.kit_account('expense')
        cls.equity = cls.kit_account('equity')
        cls.customer = cls.env['res.partner'].create({'name': 'Kit CF Customer'})
        # opening cash, the year before
        cls.kit_entry(cls.ymd(6, 1, 2), [(cls.bank_account, 10000, 0), (cls.equity, 0, 10000)])
        # customer invoice 1000 + 15% tax, paid through outstanding receipts
        cls.invoice = cls.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cls.customer.id, 'invoice_date': cls.ymd(1, 10, 1),
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 1000,
                                                 'tax_ids': [Command.set(cls.tax_sale_a.ids)]})]})
        cls.invoice.action_post()
        cls.income_account = cls.invoice.invoice_line_ids.account_id
        cls.receivable = cls.invoice.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')

    def pay(self, amount, pay_day, bank_day):
        """Payment entry (outstanding / receivable, matched with the
        invoice), then the bank line (bank / outstanding, matched)."""
        payment = self.kit_entry(pay_day, [(self.outstanding, amount, 0),
                                           (self.receivable.account_id, 0, amount, self.customer)])
        (payment.line_ids.filtered(lambda l: l.account_id == self.receivable.account_id) | self.receivable).reconcile()
        bank = self.kit_entry(bank_day, [(self.bank_account, amount, 0), (self.outstanding, 0, amount)])
        (bank.line_ids | payment.line_ids).filtered(lambda l: l.account_id == self.outstanding).reconcile()
        return payment, bank

    def standard_year(self):
        self.pay(1150, self.ymd(2, 1, 1), self.ymd(2, 3, 1))
        self.kit_entry(self.ymd(3, 1, 1), [(self.bank_account, 5000, 0), (self.loan, 0, 5000)])
        self.kit_entry(self.ymd(4, 1, 1), [(self.fixed, 2000, 0), (self.bank_account, 0, 2000)])
        self.kit_entry(self.ymd(5, 1, 1), [(self.bank2.default_account_id, 300, 0), (self.bank_account, 0, 300)])
        self.kit_entry(self.ymd(6, 1, 1), [(self.expense, 100, 0), (self.bank_account, 0, 100)])

    def report(self, **options):
        options = dict({'date_preset': 'custom', 'date_from': '%s-01-01' % self.y,
                        'date_to': '%s-12-31' % self.y, 'unfold_all': True}, **options)
        return self.by_id(self.dyn('cash_flow').get_report(options))

    def test_activities_and_tie(self):
        """Opening 10000; operating in 1150 on the receivable, out 100;
        investing out 2000; financing in 5000; the bank transfer counts
        zero; closing = opening + net change = the cash accounts."""
        self.standard_year()
        lines = self.report()
        self.assertAmount(lines['opening']['columns'][0], 10000)
        self.assertAmount(lines['in_operating']['columns'][0], 1150)
        self.assertAmount(lines['out_operating']['columns'][0], -100)
        self.assertAmount(lines['out_investing']['columns'][0], -2000)
        self.assertAmount(lines['in_financing']['columns'][0], 5000)
        self.assertAmount(lines['net']['columns'][0], 4050)
        self.assertAmount(lines['closing']['columns'][0], 14050)
        self.assertNotIn('difference', lines)
        self.assertAmount(lines['account_in_operating_%s' % self.receivable.account_id.id]['columns'][0], 1150)
        self.assertNotIn('account_in_operating_%s' % self.outstanding.id, lines)
        cash = sum(self.env['account.move.line'].search([
            ('account_id', 'in', (self.bank_account | self.bank2.default_account_id).ids),
            ('parent_state', '=', 'posted'), ('date', '<=', self.ymd(12, 31, 1))]).mapped('balance'))
        self.assertAmount(cash, 14050)
        action = self.dyn('cash_flow').action_open_line(
            {'date_preset': 'custom', 'date_from': '%s-01-01' % self.y, 'date_to': '%s-12-31' % self.y},
            'account_out_investing_%s' % self.fixed.id)
        self.assertEqual(action['params']['options']['account_ids'], self.fixed.ids)
        # a bank line not reconciled stays on the suspense account, so marked
        suspense = self.bank.suspense_account_id
        self.kit_entry(self.ymd(7, 1, 1), [(self.bank_account, 40, 0), (suspense, 0, 40)])
        self.assertIn('(not matched yet)', self.report()['account_in_operating_%s' % suspense.id]['name'])

    def test_tag_overrides_type(self):
        """A core cash flow tag decides the activity before the type."""
        self.standard_year()
        self.loan.tag_ids = [Command.link(self.env.ref('account.account_tag_operating').id)]
        lines = self.report()
        self.assertAmount(lines['in_financing']['columns'][0], 0)
        self.assertAmount(lines['in_operating']['columns'][0], 6150)

    def test_show_what_was_paid(self):
        """Direct method: a half-paid invoice splits the receipt over its
        sales line and its tax line."""
        self.pay(575, self.ymd(2, 1, 1), self.ymd(2, 3, 1))
        lines = self.report(show_paid=True)
        self.assertAmount(lines['in_operating']['columns'][0], 575)
        self.assertAmount(lines['account_in_operating_%s' % self.income_account.id]['columns'][0], 500)
        tax_account = self.tax_sale_a.invoice_repartition_line_ids.account_id
        self.assertAmount(lines['account_in_operating_%s' % tax_account.id]['columns'][0], 75)
        self.assertAmount(lines['closing']['columns'][0], 10575)

    def test_outstanding_as_cash(self):
        """With payments not yet on a statement as cash, the receipt counts
        on the payment date and the bank line is a transfer."""
        self.pay(1150, self.ymd(12, 20, 1), self.ymd(1, 5, 0))
        plain = self.report()
        self.assertAmount(plain['in_operating']['columns'][0], 0)
        as_cash = self.report(outstanding_as_cash=True)
        self.assertAmount(as_cash['in_operating']['columns'][0], 1150)
        self.assertAmount(as_cash['closing']['columns'][0], 11150)
        self.assertNotIn('difference', as_cash)

    def test_comparison_and_months(self):
        """Comparison with the year before (variance), month columns with
        each month's opening and closing."""
        self.standard_year()
        compared = self.report(comparison={'periods': 1, 'type': 'last_year'})
        self.assertAmount(compared['opening']['columns'][1], 0)
        self.assertAmount(compared['in_financing']['columns'][1], 10000)  # the equity input
        self.assertAmount(compared['in_financing']['columns'][2], -5000)  # variance
        report = self.dyn('cash_flow').get_report({
            'date_preset': 'custom', 'date_from': '%s-01-01' % self.y, 'date_to': '%s-06-30' % self.y,
            'columns_by': 'month'})
        self.assertEqual(len(report['columns']), 7)
        lines = self.by_id(report)
        self.assertAmount(lines['closing']['columns'][2], 16150)  # end of March
        self.assertAmount(lines['opening']['columns'][3], 16150)  # start of April
        self.assertAmount(lines['in_financing']['columns'][6], 5000)  # Total
