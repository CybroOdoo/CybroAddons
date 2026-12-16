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
from dateutil.relativedelta import relativedelta

from odoo import Command
from odoo.tests import new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestAccountingMenus(AccountingKitTestCommon):
    """Accounting menu: Transactions (Journal Items, Items by Journal,
    Ledger by Account / Partner, Amounts to Settle); Bank & Cash (All
    Payments, Internal Transfers); Management > Depreciation Calendar.
    Reconciliation menu (credit card statements only with a credit card
    journal, reconciliation models and matching rules)."""

    def menu(self, xmlid):
        return self.env.ref('base_accounting_kit.' + xmlid)

    def items(self, action, extra=()):
        return self.env['account.move.line'].search(safe_eval(action.domain or '[]') + list(extra))

    def test_transactions(self):
        """The new lists sit in Transactions after Journal Entries and open
        the right items."""
        folder = self.env.ref('account.account_transactions_menu')
        names = [m.name for m in folder.child_id.sorted(lambda m: (m.sequence, m.id))]
        self.assertEqual(names[:6], ['Journal Entries', 'Journal Items', 'Items by Journal', 'Ledger by Account',
                                     'Ledger by Partner', 'Amounts to Settle'])
        self.assertEqual(self.menu('menu_transactions_journal_items').action,
                         self.env.ref('account.action_account_moves_all'))
        by_journal = self.env.ref('base_accounting_kit.action_items_by_journal')
        self.assertIn("'search_default_journal': 1", by_journal.context)
        self.assertIn("'search_default_group_by_account': 1",
                      self.env.ref('base_accounting_kit.action_ledger_by_account').context)
        customer = self.env['res.partner'].create({'name': 'Kit menus customer'})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': customer.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 100,
                                                 'tax_ids': [Command.clear()]})]})
        invoice.action_post()
        by_partner = self.items(self.env.ref('base_accounting_kit.action_ledger_by_partner'),
                                [('move_id', '=', invoice.id)])
        self.assertEqual(by_partner.account_id.account_type, 'asset_receivable')
        self.assertEqual(len(self.items(by_journal, [('move_id', '=', invoice.id)])), 2)
        self.assertEqual(self.menu('menu_transactions_amounts_to_settle').action,
                         self.env.ref('account.action_amounts_to_settle'))

    def test_credit_card_menu_follows_journals(self):
        """Credit Card Statements is hidden for a company without a credit
        card journal and shows once one is created (menus cache refreshed)."""
        company = self.env['res.company'].create({'name': 'Kit menus company'})
        user = new_test_user(self.env, login='kit_menus_acc', groups='account.group_account_manager,base.group_user',
                             company_id=company.id, company_ids=[Command.set(company.ids)])
        menu = self.menu('menu_bank_cash_credit_statements')
        Menu = self.env['ir.ui.menu'].with_user(user)
        self.assertNotIn(menu.id, Menu.load_menus(False))
        self.env['account.journal'].create({'name': 'Kit card', 'code': 'KCARD', 'type': 'credit',
                                            'company_id': company.id})
        self.assertIn(menu.id, Menu.load_menus(False))
        all_payments = self.menu('menu_bank_cash_all_payments')
        self.assertEqual(all_payments.action, self.env.ref('account.action_account_all_payments'))
        transfers = self.menu('menu_bank_cash_internal_transfers').action
        Payment = self.env['account.payment']
        own = Payment.create({'payment_type': 'outbound', 'partner_id': self.company.partner_id.id, 'amount': 50,
                              'journal_id': self.kit_journal('bank').id})
        customer = Payment.create({'payment_type': 'inbound', 'amount': 60, 'journal_id': self.kit_journal('bank').id,
                                   'partner_id': self.env['res.partner'].create({'name': 'Kit menus payer'}).id})
        listed = Payment.search(safe_eval(transfers.domain))
        self.assertIn(own, listed)
        self.assertNotIn(customer, listed)

    def children(self, menu):
        return [m.name for m in menu.child_id.sorted(lambda m: (m.sequence, m.id))]

    def test_reconciliation_menu(self):
        """Top bar: Follow-up, Budgets, Accounting, Review (no separate
        Reconciliation menu). Accounting: Transactions, Reconciliation (Bank
        Reconciliation, Open Items; Reconciliation Models and Matching Rules
        for managers), Statements (Import Statement, Bank Statements, Credit
        Card Statements, Statement Import Formats for managers), Bank & Cash.
        The report is the Reconciliation Report in Reporting."""
        top = self.children(self.env.ref('account.menu_finance'))
        order = ['Follow-up', 'Budgets', 'Accounting', 'Review']
        self.assertEqual([name for name in top if name in order], order)
        self.assertNotIn('Reconciliation', top)
        self.assertLess(top.index('Vendors'), top.index('Follow-up'))
        self.assertFalse(self.env.ref('base_accounting_kit.menu_reconciliation', raise_if_not_found=False))
        sections = self.children(self.env.ref('account.menu_finance_entries'))
        self.assertEqual(sections[:4], ['Transactions', 'Reconciliation', 'Statements', 'Bank & Cash'])
        reconcile = self.menu('menu_reconciliation_reconcile')
        self.assertEqual(self.children(reconcile),
                         ['Bank Reconciliation', 'Open Items', 'Reconciliation Models', 'Matching Rules'])
        statements = self.menu('menu_reconciliation_statements')
        self.assertEqual(self.children(statements),
                         ['Import Statement', 'Bank Statements', 'Credit Card Statements', 'Statement Import Formats'])
        manager = self.env.ref('account.group_account_manager')
        for xmlid in ('menu_config_reconcile_models', 'menu_config_matching_rules', 'menu_kit_statement_import_map'):
            self.assertEqual(self.menu(xmlid).group_ids, manager, xmlid)
        self.assertEqual(self.menu('menu_bank_cash_transactions').action,
                         self.env.ref('base_accounting_kit.action_kit_bank_reconciliation'))
        self.assertEqual(self.env.ref('base_accounting_kit.action_kit_bank_reconciliation').name, 'Bank Reconciliation')
        report = self.env.ref('base_accounting_kit.menu_bank_reconciliation_report')
        self.assertEqual((report.name, report.parent_id), ('Reconciliation Report',
                                                          self.env.ref('base_accounting_kit.account_reports_audit')))
        self.assertEqual(self.env['account.dynamic.report.bank_reconciliation']._report_title(), 'Reconciliation Report')
        self.assertEqual(self.env['ir.ui.menu'].search_count([('action', '=', 'ir.actions.client,%d' % self.env.ref(
            'base_accounting_kit.action_dynamic_bank_reconciliation').id)]), 1)
        # the To Review shortcut stays
        self.assertEqual(self.menu('menu_review_bank_transactions').action,
                         self.env.ref('base_accounting_kit.action_kit_bank_reconciliation'))

    def test_bank_and_cash_transactions(self):
        """Bank Transactions lists bank journal lines only, Cash
        Transactions cash journal lines only; a new transaction defaults to
        that kind of journal; Reconcile opens the screen on the journal."""
        bank, cash = self.kit_journal('bank'), self.kit_journal('cash')
        Line = self.env['account.bank.statement.line']
        bank_line = Line.create({'journal_id': bank.id, 'date': self.today, 'payment_ref': 'Kit bank line', 'amount': 120})
        cash_line = Line.create({'journal_id': cash.id, 'date': self.today, 'payment_ref': 'Kit cash line', 'amount': -30})
        for xmlid, kind, mine, other in (('action_bank_transactions', 'bank', bank_line, cash_line),
                                         ('action_cash_transactions', 'cash', cash_line, bank_line)):
            action = self.env.ref('base_accounting_kit.' + xmlid)
            context = safe_eval(action.context)
            self.assertEqual(context['journal_types'], [kind])
            found = Line.search(safe_eval(action.domain))
            self.assertIn(mine, found)
            self.assertNotIn(other, found)
            self.assertEqual(set(found.journal_id.mapped('type')), {kind})
            new = Line.with_context(**context).default_get(['journal_id'])
            self.assertEqual(self.env['account.journal'].browse(new['journal_id']).type, kind)
            screen = Line.with_context(**context).action_open_reconcile_screen()
            self.assertEqual(screen['tag'], 'kit_bank_reconciliation')
            self.assertEqual(self.env['account.journal'].browse(screen['params']['journal_id']).type, kind)
        self.assertEqual(bank_line.action_open_reconcile_screen()['params']['journal_id'], bank.id)
        views = dict((mode, view) for view, mode in [(v.view_id, v.view_mode) for v in
                                                      self.env.ref('base_accounting_kit.action_bank_transactions').view_ids])
        self.assertEqual(views['list'], self.env.ref('base_accounting_kit.statement_line_view_list_by_kind'))
        search = Line.get_view(self.env.ref('base_accounting_kit.statement_line_view_search_by_kind').id, 'search')['arch']
        for name in ('to_reconcile', 'reconciled', 'money_in', 'money_out', 'group_journal'):
            self.assertIn(name, search)
        # the transaction form offers only the list's kind of journal
        form = Line.get_view(self.env.ref('base_accounting_kit.account_bank_statement_line_view_form').id, 'form')['arch']
        self.assertIn("context.get('journal_types'", form)

    def test_depreciation_calendar(self):
        """Lines of confirmed assets of the allowed companies; filter "Due,
        No Entry" finds due lines without an entry, "Posted" the posted ones;
        due lines red."""
        category = self.env['account.asset.category'].create({
            'name': 'Kit calendar', 'company_id': self.company.id, 'price': 0,
            'account_asset_id': self.kit_account('asset_fixed').id,
            'account_depreciation_id': self.kit_account('asset_non_current').id,
            'account_depreciation_expense_id': self.kit_account('expense_depreciation').id,
            'journal_id': self.kit_journal('general').id,
            'method': 'linear', 'method_time': 'number', 'type': 'purchase',
            'method_period': 1, 'method_number': 12})
        values = {'name': 'Kit calendar van', 'category_id': category.id, 'value': 1200,
                  'date': self.today - relativedelta(months=3), 'company_id': self.company.id,
                  'currency_id': self.company.currency_id.id}
        values.update(self.env['account.asset.asset'].onchange_category_id_values(category.id)['value'])
        asset = self.env['account.asset.asset'].create(values)
        draft = self.env['account.asset.asset'].create(dict(values, name='Kit calendar draft'))
        asset.validate()
        action = self.env.ref('base_accounting_kit.action_depreciation_calendar')
        Line = self.env['account.asset.depreciation.line']
        lines = Line.search(safe_eval(action.domain, {'allowed_company_ids': self.company.ids}))
        self.assertIn(asset.depreciation_line_ids[0], lines)
        self.assertFalse(lines & draft.depreciation_line_ids)
        search = Line.get_view(action.search_view_id.id, 'search')['arch']
        self.assertIn('due_no_entry', search)
        due = asset.depreciation_line_ids.filtered(lambda l: l.depreciation_date <= self.today and not l.move_check)
        self.assertEqual(Line.search([('asset_id', '=', asset.id), ('move_check', '=', False),
                                      ('depreciation_date', '<=', self.today)]), due)
        if due:
            due[0].create_move()
            self.assertTrue(due[0].move_posted_check)
        self.assertEqual(asset.depreciation_line_ids[0].category_id, category)
        self.assertEqual(asset.depreciation_line_ids[0].currency_id, self.company.currency_id)
        arch = Line.get_view(action.view_id.id, 'list')['arch']
        self.assertIn('decoration-danger', arch)
        self.assertIn('Book Value', arch)
        # running totals: not added up in group rows
        fields_info = Line.fields_get(['depreciated_value', 'remaining_value', 'amount'], ['aggregator'])
        self.assertEqual(fields_info['amount'].get('aggregator'), 'sum')
        self.assertFalse(fields_info['depreciated_value'].get('aggregator'))
        self.assertFalse(fields_info['remaining_value'].get('aggregator'))
