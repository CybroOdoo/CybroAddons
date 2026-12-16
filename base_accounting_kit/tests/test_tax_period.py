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
from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestTaxPeriod(AccountingKitTestCommon):
    """Tax Periods: the closing entry clears the tax accounts into
    Tax Payable / Receivable with the Tax Report's net; drafts block,
    periods in order and without overlap; Reopen reverses; late items go
    to the next period; cash-basis taxes when paid; rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.y = cls.year - 1
        cls.customer = cls.env['res.partner'].create({'name': 'Kit TP Customer'})
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit TP Vendor'})
        cls.tax_payable = cls.env['account.account'].create({
            'code': 'KITTAXP', 'name': 'Kit Tax Payable', 'account_type': 'liability_current',
            'company_ids': [Command.set(cls.company.ids)]})
        cls.tax_receivable = cls.env['account.account'].create({
            'code': 'KITTAXR', 'name': 'Kit Tax Receivable', 'account_type': 'asset_current',
            'company_ids': [Command.set(cls.company.ids)]})
        cls.chief = new_test_user(
            cls.env, login='kit_tp_chief', groups='base_accounting_kit.group_account_chief,base.group_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.accountant = new_test_user(
            cls.env, login='kit_tp_accountant', groups='account.group_account_user,base.group_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])

    def invoice(self, move_type, amount, tax, day, post=True):
        partner = self.customer if move_type.startswith('out') else self.vendor
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day,
            'invoice_line_ids': [Command.create({
                'name': 'x', 'quantity': 1, 'price_unit': amount, 'tax_ids': [Command.set(tax.ids)]})]})
        if post:
            move.action_post()
        return move

    def period(self, month=1, length='quarter', **vals):
        return self.env['account.tax.period'].create(dict({
            'company_id': self.company.id, 'date_from': date(self.y, month, 1), 'period_length': length,
            'journal_id': self.kit_journal('general').id,
            'payable_account_id': self.tax_payable.id,
            'receivable_account_id': self.tax_receivable.id}, **vals))

    def tax_report_net(self, period):
        """Sales tax minus purchase tax of the Tax Report for the period."""
        totals = {}
        for line in self.dyn('tax').get_report({
                'date_preset': 'custom', 'date_from': str(period.date_from),
                'date_to': str(period.date_to)})['lines']:
            if line['id'].startswith('section_'):
                totals[line['id'][8:]] = line['columns'][1]
        return (totals.get('sale') or 0.0) - (totals.get('purchase') or 0.0)

    def tax_accounts_balance(self, period):
        accounts = (self.tax_sale_a | self.tax_purchase_a).invoice_repartition_line_ids.account_id
        return sum(self.env['account.move.line'].search([
            ('account_id', 'in', accounts.ids), ('parent_state', '=', 'posted'),
            ('date', '<=', period.date_to)]).mapped('balance'))

    def test_close_to_payable(self):
        """More tax collected than deductible: the entry clears each tax
        account and credits Tax Payable with the Tax Report's net; the
        Tax Return Lock Date moves to the period end."""
        self.invoice('out_invoice', 1000, self.tax_sale_a, date(self.y, 2, 10))
        self.invoice('out_refund', 200, self.tax_sale_a, date(self.y, 2, 12))
        self.invoice('in_invoice', 400, self.tax_purchase_a, date(self.y, 3, 5))
        period = self.period()
        self.assertEqual(period.name, 'Q1 %s' % self.y)
        self.assertEqual(period.date_to, date(self.y, 3, 31))
        self.assertAmount(period.collected_amount, 120)
        self.assertAmount(period.deductible_amount, 60)
        self.assertAmount(period.net_amount, 60)
        self.assertAmount(period.net_amount, self.tax_report_net(period))
        self.assertIn('Net tax to pay', period.summary_html)
        period.action_close()
        self.assertEqual(period.state, 'closed')
        move = period.move_id
        self.assertEqual(move.state, 'posted')
        self.assertEqual(move.date, date(self.y, 3, 31))
        net_line = move.line_ids.filtered(lambda l: l.account_id == self.tax_payable)
        self.assertAmount(net_line.credit, 60)
        self.assertFalse(move.line_ids.filtered(lambda l: l.account_id == self.tax_receivable))
        self.assertAmount(self.tax_accounts_balance(period), 0)
        self.assertEqual(self.company.tax_lock_date, date(self.y, 3, 31))
        self.assertAmount(period.net_amount, 60)
        with self.assertRaises(UserError):
            period.date_from = date(self.y, 2, 1)

    def test_name_follows_length(self):
        """Changing Quarter to Month in the form renames Q1 to the month;
        a name typed by the user is kept."""
        with Form(self.env['account.tax.period']) as form:
            form.date_from = date(self.y, 1, 1)
            self.assertEqual(form.name, 'Q1 %s' % self.y)
            form.period_length = 'month'
            self.assertEqual(form.date_to, date(self.y, 1, 31))
            self.assertEqual(form.name, date(self.y, 1, 1).strftime('%b %Y'))
        period = form.record
        period.period_length = 'quarter'
        self.assertEqual(period.name, 'Q1 %s' % self.y)
        period.name = 'Q1 %s VAT return' % self.y
        period.period_length = 'month'
        self.assertEqual(period.name, 'Q1 %s VAT return' % self.y)

    def test_close_to_receivable(self):
        """More tax deductible: Tax Receivable is debited; without the
        account set, closing explains what is missing. Nothing to clear
        closes without an entry."""
        self.invoice('in_invoice', 1000, self.tax_purchase_a, date(self.y, 1, 20))
        period = self.period(receivable_account_id=False, lock_tax_entries=False)
        self.assertAmount(period.net_amount, -150)
        self.assertIn('Net tax to get back', period.summary_html)
        with self.assertRaises(UserError):
            period.action_close()
        period.receivable_account_id = self.tax_receivable
        period.action_close()
        line = period.move_id.line_ids.filtered(lambda l: l.account_id == self.tax_receivable)
        self.assertAmount(line.debit, 150)
        self.assertFalse(self.company.tax_lock_date)
        empty = self.period(month=4)
        empty.action_close()
        self.assertEqual(empty.state, 'closed')
        self.assertFalse(empty.move_id)

    def test_checks_order_overlap(self):
        """Draft entries with taxes block closing; periods cannot overlap
        and close in order."""
        draft = self.invoice('out_invoice', 100, self.tax_sale_a, date(self.y, 2, 1), post=False)
        q1 = self.period()
        self.assertEqual(q1.draft_count, 1)
        with self.assertRaises(UserError):
            q1.action_close()
        draft.action_post()
        q1.invalidate_recordset()
        self.assertEqual(q1.draft_count, 0)
        with self.assertRaises(ValidationError):
            self.period(month=3)
        q2 = self.period(month=4)
        with self.assertRaises(UserError):
            q2.action_close()
        q1.action_close()
        q2.action_close()
        self.assertEqual(q2.state, 'closed')

    def test_reopen(self):
        """Only the last closed period reopens: the closing entry is
        reversed and the previous Tax Return Lock Date comes back."""
        self.invoice('out_invoice', 1000, self.tax_sale_a, date(self.y, 1, 15))
        self.invoice('out_invoice', 500, self.tax_sale_a, date(self.y, 4, 15))
        q1, q2 = self.period(), self.period(month=4)
        q1.action_close()
        q2.action_close()
        self.assertEqual(self.company.tax_lock_date, date(self.y, 6, 30))
        with self.assertRaises(UserError):
            q1.action_reopen()
        entry = q2.move_id
        q2.action_reopen()
        self.assertEqual(q2.state, 'open')
        self.assertFalse(q2.move_id)
        self.assertEqual(entry.reversal_move_ids.state, 'posted')
        self.assertEqual(self.company.tax_lock_date, date(self.y, 3, 31))
        self.assertAmount(q2.net_amount, 75)
        q2.action_close()
        self.assertAmount(q2.move_id.line_ids.filtered(
            lambda l: l.account_id == self.tax_payable).credit, 75)

    def test_late_items_next_period(self):
        """A tax item posted in a closed period (no lock) is cleared by the
        next period; items before the first period are left out."""
        self.invoice('out_invoice', 900, self.tax_sale_a, date(self.y - 1, 12, 20))
        self.invoice('out_invoice', 1000, self.tax_sale_a, date(self.y, 1, 15))
        q1 = self.period(lock_tax_entries=False)
        self.assertAmount(q1.net_amount, 150)
        q1.action_close()
        late = self.invoice('out_invoice', 200, self.tax_sale_a, date(self.y, 2, 1))
        # one transaction in tests: the late items get a create date after the
        # closing, in the same second (the ORM compares datetimes to the second)
        self.env.flush_all()
        self.env.cr.execute("UPDATE account_move_line SET create_date = %s WHERE move_id = %s",
                            [q1.closed_on.replace(microsecond=0) + timedelta(microseconds=300000)
                             if q1.closed_on.microsecond < 300000 else q1.closed_on + timedelta(microseconds=1),
                             late.id])
        self.env.invalidate_all()
        self.invoice('out_invoice', 400, self.tax_sale_a, date(self.y, 5, 1))
        q2 = self.period(month=4)
        self.assertEqual(q2.late_count, 1)
        self.assertAmount(q2.net_amount, 90)
        q2.action_close()
        self.assertAmount(q2.move_id.line_ids.filtered(
            lambda l: l.account_id == self.tax_payable).credit, 90)

    def test_cash_basis_when_paid(self):
        """A tax based on payment is cleared in the period of the payment,
        like the Tax Report counts it."""
        self.company.tax_exigibility = True
        transition = self.env['account.account'].create({
            'code': 'KITTPCABA', 'name': 'Kit TP transition', 'account_type': 'liability_current',
            'reconcile': True, 'company_ids': [Command.set(self.company.ids)]})
        caba = self.env['account.tax'].create({
            'name': 'Kit TP CABA 10%', 'amount': 10, 'amount_type': 'percent', 'type_tax_use': 'sale',
            'tax_exigibility': 'on_payment', 'cash_basis_transition_account_id': transition.id,
            'company_id': self.company.id})
        tax_account = self.tax_sale_a.invoice_repartition_line_ids.account_id
        (caba.invoice_repartition_line_ids | caba.refund_repartition_line_ids).filtered(
            lambda r: r.repartition_type == 'tax').account_id = tax_account
        invoice = self.invoice('out_invoice', 1000, caba, date(self.y, 1, 10))
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({
                'amount': 550, 'payment_date': date(self.y, 2, 10)})._create_payments()
        jan = self.period(length='month')
        feb = self.period(month=2, length='month')
        self.assertAmount(jan.net_amount, 0)
        self.assertAmount(feb.net_amount, 50)
        self.assertAmount(feb.net_amount, self.tax_report_net(feb))

    def test_rights_and_next_period(self):
        """Accountants can read but not close; Start Next Period continues
        after the last period with its settings."""
        self.invoice('out_invoice', 100, self.tax_sale_a, date(self.y, 1, 15))
        q1 = self.period()
        self.assertTrue(q1.with_user(self.accountant).net_amount)
        with self.assertRaises((AccessError, UserError)):
            q1.with_user(self.accountant).action_close()
        action = self.env['account.tax.period'].with_user(self.chief).with_context(
            allowed_company_ids=self.company.ids).action_create_next_period()
        q2 = self.env['account.tax.period'].browse(action['res_id'])
        self.assertEqual(q2.date_from, date(self.y, 4, 1))
        self.assertEqual(q2.date_to, date(self.y, 6, 30))
        self.assertEqual(q2.payable_account_id, self.tax_payable)
        q1.with_user(self.chief).action_close()
        self.assertEqual(q1.state, 'closed')
