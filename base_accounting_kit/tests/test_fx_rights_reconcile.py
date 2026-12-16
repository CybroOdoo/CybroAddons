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
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestFxRightsReconcile(AccountingKitTestCommon):
    """FX revaluation, access rights and the reconciliation widget."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref('base.EUR')
        cls.eur.active = True
        cls.d1, cls.d2 = cls.ymd(1, 10), cls.ymd(2, 28)
        cls.env['res.currency.rate'].create([
            {'currency_id': cls.eur.id, 'rate': 0.5, 'name': cls.d1 - timedelta(days=30), 'company_id': cls.company.id},
            {'currency_id': cls.eur.id, 'rate': 0.4, 'name': cls.d2 - timedelta(days=1), 'company_id': cls.company.id}])
        cls.customer = cls.env['res.partner'].create({'name': 'Kit FX Customer'})
        cls.eur_bank = cls.env['account.journal'].create({
            'name': 'Kit Bank EUR', 'type': 'bank', 'code': 'KBEUR', 'currency_id': cls.eur.id})

    def eur_invoice(self, partner, amount, day, move_type='out_invoice'):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'currency_id': self.eur.id, 'invoice_date': day,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        return move

    def make_user(self, login, group):
        return self.env['res.users'].create({
            'name': login, 'login': login, 'group_ids': [(6, 0, [self.env.ref(group).id])],
            'company_id': self.company.id, 'company_ids': [(6, 0, self.company.ids)]})

    def statement_line(self, amount, partner=None, journal=None):
        return self.env['account.bank.statement.line'].create({
            'journal_id': (journal or self.kit_journal('bank')).id, 'date': self.d2,
            'payment_ref': 'L%s' % amount, 'amount': amount, 'partner_id': partner.id if partner else False})

    # ------------------------------------------------------------------ FX
    def test_fx_revaluation(self):
        """Receivables are revalued per partner, foreign-currency bank
        accounts too, later invoices are left out; the entry carries the
        partner and is reversed the next day."""
        income = self.kit_account('income')
        invoice = self.eur_invoice(self.customer, 100, self.d1)
        receivable = invoice.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable').account_id
        self.eur_invoice(self.customer, 40, self.d2 + timedelta(days=5))
        bank_account = self.eur_bank.default_account_id
        self.env['account.move'].create({
            'move_type': 'entry', 'date': self.d1, 'journal_id': self.kit_journal('general').id,
            'line_ids': [Command.create({'account_id': bank_account.id, 'currency_id': self.eur.id,
                                         'amount_currency': 100, 'balance': 200, 'name': 'in'}),
                         Command.create({'account_id': income.id, 'currency_id': self.eur.id,
                                         'amount_currency': -100, 'balance': -200, 'name': 'in'})]}).action_post()
        gain = self.env['account.account'].create({'name': 'Kit FX gain', 'code': 'KFXG', 'account_type': 'income_other'})
        loss = self.env['account.account'].create({'name': 'Kit FX loss', 'code': 'KFXL', 'account_type': 'expense'})
        wizard = self.env['account.fx.revaluation'].create({
            'date': self.d2, 'journal_id': self.kit_journal('general').id,
            'gain_account_id': gain.id, 'loss_account_id': loss.id, 'auto_reverse': True})
        self.env.flush_all()
        adjustments = wizard._get_revaluation_lines()
        self.assertTrue(any(k[0] == receivable and k[1] == self.customer and abs(v - 50) < 0.005
                            for k, v in adjustments.items()))
        self.assertTrue(any(k[0] == bank_account and abs(v - 50) < 0.005 for k, v in adjustments.items()))
        self.assertFalse(any(k[0] == receivable and abs(v - 70) < 0.005 for k, v in adjustments.items()))
        moves = self.env['account.move'].search(wizard.action_revaluate()['domain'], order='date')
        line = moves[0].line_ids.filtered(lambda l: l.account_id == receivable)
        self.assertEqual((line.partner_id, line.currency_id, line.amount_currency), (self.customer, self.eur, 0))
        self.assertAmount(line.balance, 50)
        self.assertAmount(moves[0].line_ids.filtered(lambda l: l.account_id == gain).balance, -100)
        self.assertEqual(moves[0].state, 'posted')
        self.assertEqual(moves[1].date, self.d2 + timedelta(days=1))

    def fx_wizard(self, user=None, **vals):
        gain = self.env['account.account'].search([('code', '=', 'KFXG2')]) or self.env['account.account'].create(
            {'name': 'Kit FX gain 2', 'code': 'KFXG2', 'account_type': 'income_other'})
        loss = self.env['account.account'].search([('code', '=', 'KFXL2')]) or self.env['account.account'].create(
            {'name': 'Kit FX loss 2', 'code': 'KFXL2', 'account_type': 'expense'})
        Wizard = self.env['account.fx.revaluation'].with_user(user) if user else self.env['account.fx.revaluation']
        return Wizard.create(dict({
            'date': self.d2, 'journal_id': self.kit_journal('general').id,
            'gain_account_id': gain.id, 'loss_account_id': loss.id, 'auto_reverse': True}, **vals))

    def receivable_row(self, wizard):
        return wizard.line_ids.filtered(
            lambda r: r.account_id.account_type == 'asset_receivable' and r.partner_id == self.customer)

    def test_fx_preview_and_once_per_date(self):
        """the preview shows the open amount, booked, closing rate,
        revalued amount and adjustment, posted as shown; the same date
        cannot be revalued twice until that entry is cancelled; a row left
        out is not posted."""
        self.eur_invoice(self.customer, 100, self.d1)
        wizard = self.fx_wizard()
        row = self.receivable_row(wizard)
        self.assertAmount(row.amount_currency, 100)
        self.assertAmount(row.booked_amount, 200)
        self.assertAmount(row.revalued_amount, 250)
        self.assertAlmostEqual(row.closing_rate, 2.5, places=4)
        self.assertAmount(row.adjustment, 50)
        self.assertAmount(wizard.gain_total, 50)
        moves = self.env['account.move'].search(wizard.action_revaluate()['domain'], order='date')
        reval, reversal = moves
        self.assertEqual(reval.fx_revalued_as_of, self.d2)
        self.assertFalse(reversal.fx_revalued_as_of)
        self.assertAmount(reval.line_ids.filtered(lambda l: l.partner_id == self.customer).balance, 50)
        again = self.fx_wizard()
        self.assertEqual(again.existing_move_id, reval)
        with self.assertRaises(UserError):
            again.action_revaluate()
        self.assertFalse(self.fx_wizard(date=self.d2 + timedelta(days=2)).existing_move_id)
        (reval | reversal).button_draft()
        (reval | reversal).button_cancel()
        third = self.fx_wizard()
        self.assertFalse(third.existing_move_id)
        self.receivable_row(third).include = False
        self.assertAmount(third.gain_total, 0)
        with self.assertRaises(UserError):  # nothing left to post
            third.action_revaluate()

    def test_fx_open_amount_at_date(self):
        """an invoice paid after the revaluation date is still
        revalued; only payments matched up to the date reduce it."""
        invoice = self.eur_invoice(self.customer, 100, self.d1)
        for amount, day in ((40, self.d2 - timedelta(days=10)), (60, self.d2 + timedelta(days=5))):
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=invoice.ids).create({
                    'amount': amount, 'currency_id': self.eur.id, 'payment_date': day})._create_payments()
        self.assertEqual(invoice.payment_state, 'paid')
        row = self.receivable_row(self.fx_wizard())
        self.assertAmount(row.amount_currency, 60)
        self.assertAmount(row.booked_amount, 120)
        self.assertAmount(row.adjustment, 30)

    def test_fx_preview_on_the_form(self):
        """the preview fills on the unsaved form (onchange), as in
        the web client."""
        self.eur_invoice(self.customer, 100, self.d1)
        with Form(self.env['account.fx.revaluation']) as form:
            form.date = self.d2
            self.assertTrue(form.line_ids)
            self.assertAmount(form.gain_total, 50)
            form.journal_id = self.kit_journal('general')
            form.gain_account_id = self.kit_account('income_other')
            form.loss_account_id = self.kit_account('expense')

    def test_fx_locked_date(self):
        """A revaluation dated in a locked period is refused (core would
        book it after the lock and its reversal before it)."""
        self.eur_invoice(self.customer, 100, self.d1)
        self.company.fiscalyear_lock_date = self.d2
        wizard = self.fx_wizard()
        with self.assertRaisesRegex(UserError, 'locked'):
            wizard.action_revaluate()
        self.assertFalse(self.env['account.move'].search([('fx_revalued_as_of', '=', self.d2)]))

    def test_fx_post_chief_only(self):
        """an accountant sees the preview but cannot post."""
        self.eur_invoice(self.customer, 100, self.d1)
        accountant = self.make_user('kit_fx_acc', 'account.group_account_user')
        wizard = self.fx_wizard(user=accountant)
        self.assertFalse(wizard.can_post)
        self.assertAmount(self.receivable_row(wizard).adjustment, 50)
        with self.assertRaises(UserError):
            wizard.action_revaluate()

    # ------------------------------------------------------------------ Rights
    def test_access_rights(self):
        """Invoicing users print invoice copies; accountants manage assets;
        Chief Accountant no longer implies Administrator."""
        invoice = self.eur_invoice(self.customer, 100, self.d1)
        invoicing = self.make_user('kit_inv', 'account.group_account_invoice')
        self.kit_journal('sale').with_user(invoicing).multiple_invoice_ids.read(['id'])
        report = self.env.ref('base_accounting_kit.report_multiple_invoice_copies')
        report.with_user(invoicing)._render_qweb_html(report.report_name, invoice.ids)
        accountant = self.make_user('kit_accu', 'account.group_account_user')
        category = self.env['account.asset.category'].create({
            'name': 'Kit rights', 'company_id': self.company.id, 'price': 0,
            'account_asset_id': self.kit_account('asset_fixed').id,
            'account_depreciation_id': self.kit_account('asset_non_current').id,
            'account_depreciation_expense_id': self.kit_account('expense_depreciation').id,
            'journal_id': self.kit_journal('general').id, 'method_number': 12, 'method_period': 1})
        Asset = self.env['account.asset.asset']
        values = {'name': 'Kit rights asset', 'category_id': category.id, 'value': 1200,
                  'date': (self.today - relativedelta(months=2)).replace(day=1)}
        values.update(Asset.onchange_category_id_values(category.id)['value'])
        asset = Asset.create(values).with_user(accountant)
        asset.compute_depreciation_board()
        asset.validate()
        self.env['asset.modify'].with_user(accountant).with_context(active_id=asset.id).create(
            {'name': 'x', 'method_number': 18, 'method_period': 1}).modify()
        asset.pause()
        self.assertEqual(asset.state, 'paused')
        chief = self.env.ref('base_accounting_kit.group_account_chief')
        self.assertNotIn(self.env.ref('account.group_account_manager'), chief.implied_ids)
        chief_user = self.make_user('kit_chief', 'base_accounting_kit.group_account_chief')
        self.assertFalse(chief_user.has_group('account.group_account_manager'))
        self.assertTrue(chief_user.has_group('account.group_account_user'))

    # ------------------------------------------------------------------ Widget
    def test_manual_operation(self):
        """A manual operation applies its tax and analytic and reconciles."""
        expense = self.kit_account('expense')
        plan = self.env['account.analytic.plan'].create({'name': 'Kit rec plan'})
        analytic = self.env['account.analytic.account'].create({'name': 'Dept', 'plan_id': plan.id})
        line = self.statement_line(-115)
        line.write({'account_id': expense.id, 'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                    'analytic_distribution': {str(analytic.id): 100}})
        line.button_validation()
        items = line.move_id.line_ids
        base = items.filtered(lambda l: l.account_id == expense)
        self.assertAmount(base.balance, 100)
        self.assertEqual(base.analytic_distribution, {str(analytic.id): 100})
        self.assertEqual(len(items.filtered('tax_repartition_line_id')), 1)
        self.assertAmount(sum(items.mapped('balance')), 0)
        self.assertTrue(line.is_reconciled)

    def test_reconcile_models(self):
        """Reconcile models apply all their lines (percentages, fixed fee,
        analytic, label); a partial model leaves the rest open."""
        acc_a = self.env['account.account'].create({'name': 'Kit A', 'code': 'KRA', 'account_type': 'income'})
        acc_b = self.env['account.account'].create({'name': 'Kit B', 'code': 'KRB', 'account_type': 'income_other'})
        fees = self.env['account.account'].create({'name': 'Kit fees', 'code': 'KRF', 'account_type': 'expense'})
        Model = self.env['account.reconcile.model']
        split = Model.create({'name': 'Kit split', 'line_ids': [
            Command.create({'account_id': acc_a.id, 'amount_type': 'percentage', 'amount_string': '80'}),
            Command.create({'account_id': acc_b.id, 'amount_type': 'percentage', 'amount_string': '100', 'label': 'Rest'})]})
        line = self.statement_line(1000)
        line.action_apply_reconcile_model(split.id)
        items = line.move_id.line_ids
        self.assertAmount(items.filtered(lambda l: l.account_id == acc_a).balance, -800)
        rest = items.filtered(lambda l: l.account_id == acc_b)
        self.assertAmount(rest.balance, -200)
        self.assertEqual(rest.name, 'Rest')
        self.assertTrue(line.is_reconciled)
        fee = Model.create({'name': 'Kit fee', 'line_ids': [
            Command.create({'account_id': fees.id, 'amount_type': 'fixed', 'amount_string': '-10'}),
            Command.create({'account_id': acc_a.id, 'amount_type': 'percentage', 'amount_string': '100'})]})
        line = self.statement_line(990)
        line.action_apply_reconcile_model(fee.id)
        self.assertAmount(line.move_id.line_ids.filtered(lambda l: l.account_id == fees).balance, 10)
        half = Model.create({'name': 'Kit half', 'line_ids': [
            Command.create({'account_id': acc_a.id, 'amount_type': 'percentage', 'amount_string': '50'})]})
        line = self.statement_line(300)
        line.action_apply_reconcile_model(half.id)
        self.assertFalse(line.is_reconciled)

    def test_auto_reconcile_foreign_currency(self):
        """A 100 EUR payment is matched with the 100 EUR invoice."""
        partner = self.env['res.partner'].create({'name': 'Kit EUR Customer'})
        invoice = self.eur_invoice(partner, 100, self.d2)
        self.eur_invoice(partner, 100, self.d2, move_type='out_refund')
        line = self.statement_line(100, partner, self.eur_bank)
        proposal = line._get_reconcile_proposal()
        self.assertEqual([line for line, _amount in proposal.get('items', [])],
                         [*invoice.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')])
