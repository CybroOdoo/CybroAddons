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
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestReviewMenu(AccountingKitTestCommon):
    """Review menu: Review Overview, To Review (Back in Draft, Payments Not
    Matched, Bank Suspense Items, Items Without a Partner), Health Checks
    (Possible Duplicates, Unusual Bills, Bank / Cash Below Zero,
    Depreciation Not Posted, Lines Without Tax), Control (Manual Entries on
    P&L, Unsecured Entries, Data Integrity Check); each list finds the
    right records; the overview counts them; rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Review = cls.env['account.review']
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit review vendor'})
        cls.customer = cls.env['res.partner'].create({'name': 'Kit review customer'})

    def found(self, key):
        action = self.Review.action_open_check(key)
        return self.env[action['res_model']].search(action['domain'])

    def document(self, move_type, partner, amount, day, ref=False, post=True, tax=False):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day, 'ref': ref,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)] if tax else [Command.clear()]})]})
        if post:
            move.action_post()
        return move

    def test_menu_layout(self):
        """Review: Review Overview, To Review, Health Checks, Control, with
        the lists in order."""
        def names(menu):
            return [m.name for m in menu.child_id.sorted(lambda m: (m.sequence, m.id))]
        root = self.env.ref('account.account_audit_menu')
        self.assertEqual(names(root)[:4], ['Review Overview', 'To Review', 'Health Checks', 'Control'])
        self.assertEqual(names(self.env.ref('base_accounting_kit.menu_review_to_review')), [
            'Entries to Review', 'Draft Entries', 'Back in Draft', 'Bank Reconciliation', 'Open Items',
            'Payments Not Matched', 'Bank Suspense Items', 'Items Without a Partner', 'Scheduled Entries'])
        self.assertEqual(names(self.env.ref('base_accounting_kit.menu_review_health')), [
            'Possible Duplicates', 'Unusual Bills', 'Bank / Cash Below Zero', 'Depreciation Not Posted',
            'Lines Without Tax'])
        control = names(self.env.ref('account.account_audit_control_menu'))
        self.assertEqual(control[-3:], ['Manual Entries on P&L', 'Unsecured Entries', 'Data Integrity Check'])
        self.assertEqual(self.env.ref('base_accounting_kit.menu_review_integrity').group_ids,
                         self.env.ref('account.group_account_manager'))
        # the menus show for an accountant (their server actions are on a readable model)
        accountant = new_test_user(self.env, login='kit_review_acc', groups='account.group_account_user,base.group_user',
                                   company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        visible = self.env['ir.ui.menu'].with_user(accountant).load_menus(False)
        for xmlid in ('menu_review_back_in_draft', 'menu_review_duplicates', 'menu_review_manual_pl', 'menu_review_overview'):
            self.assertIn(self.env.ref('base_accounting_kit.' + xmlid).id, visible, xmlid)
        self.assertNotIn(self.env.ref('base_accounting_kit.menu_review_integrity').id, visible)
        # running a menu's server action gives the list
        server = self.env.ref('base_accounting_kit.action_review_bank_suspense').with_user(accountant)
        result = server.with_context(allowed_company_ids=self.company.ids).run()
        self.assertEqual(result['res_model'], 'account.move.line')

    def test_to_review_lists(self):
        """Back in Draft, Payments Not Matched, Bank Suspense Items, Items
        Without a Partner."""
        entry = self.kit_entry(self.today, [(self.kit_account('expense'), 10, 0), (self.kit_account('asset_current'), 0, 10)])
        entry.button_draft()
        never = self.kit_entry(self.today, [(self.kit_account('expense'), 5, 0), (self.kit_account('asset_current'), 0, 5)],
                               post=False)
        self.assertIn(entry, self.found('back_in_draft'))
        self.assertNotIn(never, self.found('back_in_draft'))

        bank = self.kit_journal('bank')
        outstanding = self.env['account.account'].create({
            'code': 'KITREVOUT', 'name': 'Kit review outstanding', 'account_type': 'asset_current',
            'reconcile': True, 'company_ids': [Command.set(self.company.ids)]})
        bank.inbound_payment_method_line_ids[:1].payment_account_id = outstanding
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': self.customer.id,
            'amount': 75, 'journal_id': bank.id,
            'payment_method_line_id': bank.inbound_payment_method_line_ids[:1].id})
        payment.action_post()
        unmatched = self.found('payments_unmatched')
        self.assertIn(payment.move_id.line_ids.filtered(lambda l: l.account_id == outstanding), unmatched)

        line = self.env['account.bank.statement.line'].create({
            'journal_id': bank.id, 'date': self.today, 'payment_ref': 'Kit review bank', 'amount': 33})
        suspense = line.move_id.line_ids.filtered(lambda l: l.account_id == bank.suspense_account_id)
        self.assertTrue(suspense)
        self.assertIn(suspense, self.found('bank_suspense'))

        orphan = self.kit_entry(self.today, [(self.kit_account('asset_receivable'), 40, 0),
                                             (self.kit_account('income'), 0, 40)])
        receivable = orphan.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
        self.assertFalse(receivable.partner_id)
        self.assertIn(receivable, self.found('no_partner'))
        invoice = self.document('out_invoice', self.customer, 100, self.today)
        self.assertFalse(invoice.line_ids & self.found('no_partner'))

    def test_duplicates_and_unusual_bills(self):
        """Bills sharing a vendor reference and invoices with the same
        partner, amount and date are possible duplicates; a draft bill far
        above the vendor's usual amount is unusual."""
        bill_a = self.document('in_invoice', self.vendor, 300, self.today, ref='KIT-REV-1')
        bill_b = self.document('in_invoice', self.vendor, 300, self.today, ref='KIT-REV-1', post=False)
        inv_a = self.document('out_invoice', self.customer, 250, self.today)
        inv_b = self.document('out_invoice', self.customer, 250, self.today)
        single = self.document('out_invoice', self.customer, 999, self.today)
        duplicates = self.found('duplicates')
        self.assertTrue((bill_a | bill_b | inv_a | inv_b) <= duplicates)
        self.assertNotIn(single, duplicates)

        regular = self.env['res.partner'].create({'name': 'Kit review regular vendor'})
        for months in range(12, 0, -1):
            self.document('in_invoice', regular, 100 + months, self.today - relativedelta(months=months))
        big = self.document('in_invoice', regular, 50000, self.today, post=False)
        normal = self.document('in_invoice', regular, 105, self.today, post=False)
        unusual = self.found('unusual_bills')
        self.assertIn(big, unusual)
        self.assertNotIn(normal, unusual)

    def test_health_checks(self):
        """Bank / Cash Below Zero, Depreciation Not Posted, Lines Without
        Tax."""
        cash = self.kit_journal('cash')
        self.kit_entry(self.today, [(self.kit_account('expense'), 10 ** 7, 0), (cash.default_account_id, 0, 10 ** 7)])
        self.assertIn(cash, self.found('negative_cash'))

        category = self.env['account.asset.category'].create({
            'name': 'Kit review', 'company_id': self.company.id, 'price': 0,
            'account_asset_id': self.kit_account('asset_fixed').id,
            'account_depreciation_id': self.kit_account('asset_non_current').id,
            'account_depreciation_expense_id': self.kit_account('expense_depreciation').id,
            'journal_id': self.kit_journal('general').id,
            'method': 'linear', 'method_time': 'number', 'type': 'purchase',
            'method_period': 1, 'method_number': 12})
        values = {'name': 'Kit review printer', 'category_id': category.id, 'value': 1200,
                  'date': self.today - relativedelta(months=4), 'company_id': self.company.id,
                  'currency_id': self.company.currency_id.id}
        values.update(self.env['account.asset.asset'].onchange_category_id_values(category.id)['value'])
        asset = self.env['account.asset.asset'].create(values)
        asset.validate()
        due = asset.depreciation_line_ids.filtered(lambda l: not l.move_id and l.depreciation_date <= self.today)
        later = asset.depreciation_line_ids.filtered(lambda l: l.depreciation_date > self.today)
        found = self.found('depreciation_unposted')
        self.assertEqual(found & asset.depreciation_line_ids, due)
        self.assertFalse(found & later)

        product = self.env['product.product'].create({'name': 'Kit review taxed product',
                                                      'taxes_id': [Command.set(self.tax_sale_a.ids)]})
        removed = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'product_id': product.id, 'quantity': 1, 'price_unit': 80,
                                                 'tax_ids': [Command.clear()]})]})
        removed.action_post()
        untaxed_by_nature = self.document('out_invoice', self.customer, 80, self.today)
        taxed = self.document('out_invoice', self.customer, 80, self.today, tax=self.tax_sale_a)
        lines = self.found('lines_without_tax')
        self.assertIn(removed.invoice_line_ids, lines)
        self.assertFalse(taxed.invoice_line_ids & lines)
        if not untaxed_by_nature.invoice_line_ids.account_id.tax_ids:
            self.assertFalse(untaxed_by_nature.invoice_line_ids & lines)

    def test_control_lists(self):
        """Manual Entries on P&L: hand-made miscellaneous entries on income
        or expense, not invoices or payments; Unsecured Entries; Data
        Integrity Check for managers."""
        manual = self.kit_entry(self.today, [(self.kit_account('expense'), 20, 0), (self.kit_account('asset_current'), 0, 20)])
        invoice = self.document('out_invoice', self.customer, 60, self.today)
        found = self.found('manual_pl')
        self.assertIn(manual.line_ids.filtered(lambda l: l.account_id == self.kit_account('expense')), found)
        self.assertFalse(found & invoice.line_ids)
        self.assertIn(manual, self.found('unsecured'))
        action = self.Review.action_integrity_check()
        # core asks for the document layout first when the company has none
        report = action['context']['report_action'] if action['type'] == 'ir.actions.act_window' else action
        self.assertEqual(report['report_name'], 'account.report_hash_integrity')

    def test_overview_and_rights(self):
        """The overview counts each list (same rule as its menu); a
        read-only user sees only the lists of their rights and cannot open
        the others nor the integrity check."""
        self.kit_entry(self.today, [(self.kit_account('asset_receivable'), 40, 0), (self.kit_account('income'), 0, 40)])
        cards = {card['key']: card for card in self.Review.get_overview()['cards']}
        self.assertEqual(set(cards) >= {'back_in_draft', 'payments_unmatched', 'bank_suspense', 'no_partner',
                                        'duplicates', 'unusual_bills', 'negative_cash', 'depreciation_unposted',
                                        'lines_without_tax'}, True)
        self.assertNotIn('manual_pl', cards)
        self.assertEqual(cards['no_partner']['count'], len(self.found('no_partner')))
        self.assertTrue(cards['no_partner']['amount'])
        reader = new_test_user(self.env, login='kit_review_ro', groups='account.group_account_readonly,base.group_user',
                               company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        Review = self.Review.with_user(reader).with_context(allowed_company_ids=self.company.ids)
        keys = {card['key'] for card in Review.get_overview()['cards']}
        self.assertIn('no_partner', keys)
        self.assertNotIn('duplicates', keys)
        with self.assertRaises(AccessError):
            Review.action_open_check('duplicates')
        with self.assertRaises(AccessError):
            Review.action_integrity_check()
