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
import json
from datetime import date

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import Command
from odoo.tests import tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestFormPolish(AccountingKitTestCommon):
    """asset smart buttons and ribbons, Book Value column; budget
    Performance button and kanban; bank card last statement, entries to
    review and New Transaction; contact Payment Follow-up tab."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env['account.asset.category'].create({
            'name': 'Kit polish', 'company_id': cls.company.id, 'price': 0,
            'account_asset_id': cls.kit_account('asset_fixed').id,
            'account_depreciation_id': cls.kit_account('asset_non_current').id,
            'account_depreciation_expense_id': cls.kit_account('expense_depreciation').id,
            'account_disposal_id': cls.kit_account('expense').id,
            'journal_id': cls.kit_journal('general').id,
            'method': 'linear', 'method_time': 'number', 'type': 'purchase',
            'method_period': 1, 'method_number': 12})

    def arch(self, xmlid_or_model, view_type='form'):
        if '.' in xmlid_or_model and self.env.ref(xmlid_or_model, raise_if_not_found=False):
            view = self.env.ref(xmlid_or_model)
            model, view_id = view.model, view.id
        else:
            model, view_id = xmlid_or_model, False
        return etree.fromstring(self.env[model].get_view(view_id, view_type)['arch'])

    def test_asset_buttons_and_ribbons(self):
        """Bill, Value Entries and Sale Invoice buttons open the right
        records; ribbons follow Paused / Disposed / Cancelled; the board
        shows Book Value."""
        vendor = self.env['res.partner'].create({'name': 'Kit polish vendor'})
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': vendor.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'Laptop', 'quantity': 1, 'price_unit': 1200,
                                                 'tax_ids': [Command.clear()]})]})
        values = {'name': 'Kit polish laptop', 'category_id': self.category.id, 'value': 1200,
                  'date': self.today - relativedelta(months=3), 'company_id': self.company.id,
                  'currency_id': self.company.currency_id.id, 'invoice_id': bill.id}
        values.update(self.env['account.asset.asset'].onchange_category_id_values(self.category.id)['value'])
        asset = self.env['account.asset.asset'].create(values)
        asset.validate()
        self.assertEqual(asset.action_open_bill()['res_id'], bill.id)
        self.assertEqual(asset.value_entry_count, 0)
        asset._dispose(self.today, percent=25)
        self.assertEqual(asset.value_entry_count, 1)
        self.assertEqual(asset.action_open_value_entries()['res_id'], asset.disposal_move_ids.id)
        arch = self.arch('base_accounting_kit.account_asset_asset_view_form')
        ribbons = {r.get('title'): r.get('invisible') for r in arch.iter('widget') if r.get('name') == 'web_ribbon'}
        self.assertEqual(ribbons, {'Paused': "state != 'paused'", 'Disposed': "state != 'close'",
                                   'Cancelled': "state != 'cancelled'"})
        self.assertTrue(arch.xpath("//field[@name='remaining_value'][@string='Book Value']"))
        buttons = {b.get('name') for b in arch.iter('button')}
        self.assertTrue({'action_open_bill', 'action_open_value_entries', 'action_open_sale_invoice'} <= buttons)

    def test_budget_performance_and_kanban(self):
        """The Performance button opens Budget Performance on this budget
        only (a draft one too); budgets have a kanban."""
        y = self.year
        position = self.env['account.budget.post'].create({
            'name': 'Kit polish rent', 'position_type': 'expense',
            'account_ids': [Command.set(self.kit_account('expense').ids)], 'company_id': self.company.id})
        budgets = self.env['budget.budget'].create([{
            'name': name, 'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31), 'company_id': self.company.id,
            'budget_line': [Command.create({'general_budget_id': position.id, 'planned_amount': 1000,
                                            'date_from': date(y, 1, 1), 'date_to': date(y, 12, 31)})]}
            for name in ('Kit polish A', 'Kit polish B')])
        budgets[1].action_approve()
        action = budgets[0].action_open_performance()
        options = action['params']['options']
        self.assertEqual(options['budget_ids'], budgets[0].ids)
        report = self.dyn('budget').get_report(options)
        names = [line['name'] for line in report['lines'] if line['id'].startswith('budget_')]
        self.assertEqual(names, ['Kit polish A'])
        self.assertIn('Kit polish A', report['notice'])
        self.assertTrue(self.env['budget.budget'].get_view(False, 'kanban')['arch'])
        self.assertIn('kanban', self.env.ref('base_account_budget.act_budget_view').view_mode)
        form = self.arch('base_account_budget.budget_view_form')
        self.assertTrue(form.xpath("//button[@name='action_open_performance']"))

    def test_bank_card(self):
        """Bank card: last statement balance and date, entries to review
        (opening them filtered on the journal), New Transaction."""
        bank = self.kit_journal('bank')
        line = self.env['account.bank.statement.line'].create({
            'journal_id': bank.id, 'date': self.today, 'payment_ref': 'Kit polish', 'amount': 250})
        self.env['account.bank.statement'].create({
            'name': 'Kit polish statement', 'journal_id': bank.id, 'date': self.today,
            'balance_start': 0, 'balance_end_real': 250, 'line_ids': [Command.set(line.ids)]})
        line.move_id.review_state = 'todo'
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertTrue(bank.last_statement_id)
        data = bank._get_journal_dashboard_data_batched()[bank.id]
        self.assertIn('250', data['last_statement_balance'])
        self.assertEqual(data['last_statement_date'], str(self.today))
        self.assertEqual(data['entries_to_review_count'], 1)
        action = bank.action_open_entries_to_review()
        self.assertEqual(self.env['account.move'].search(action['domain']), line.move_id)
        self.assertEqual(bank.action_open_last_statement()['res_id'], bank.last_statement_id.id)
        self.assertEqual(bank.action_new_transaction()['context']['default_journal_id'], bank.id)

    def test_bank_card_without_statement(self):
        """A new bank journal with no statement yet: the card shows no
        last statement and the whole dashboard can be sent to the browser
        (it failed on a fresh database before)."""
        bank = self.env['account.journal'].create({
            'name': 'Kit empty bank', 'code': 'KEBK', 'type': 'bank'})
        self.assertFalse(bank.last_statement_id)
        data = bank._get_journal_dashboard_data_batched()[bank.id]
        self.assertIs(data['last_statement_date'], False)
        self.assertIs(data['last_statement_balance'], False)
        self.assertTrue(json.loads(bank.kanban_dashboard))

    def test_partner_followup_tab(self):
        """The contact form has a Payment Follow-up tab; its button opens
        the follow-up screen of the commercial partner."""
        company = self.env['res.partner'].create({'name': 'Kit polish customer', 'is_company': True})
        contact = self.env['res.partner'].create({'name': 'Kit polish contact', 'parent_id': company.id})
        action = contact.action_open_followup()
        self.assertEqual(action['res_id'], company.id)
        self.assertEqual(action['views'][0][0], self.env.ref('base_accounting_kit.res_partner_followup_view_form').id)
        form = self.arch('res.partner')
        page = form.xpath("//page[@name='payment_followup']")
        self.assertTrue(page)
        self.assertTrue(page[0].xpath(".//field[@name='total_overdue']"))
