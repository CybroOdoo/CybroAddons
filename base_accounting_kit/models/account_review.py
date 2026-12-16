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

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

RECEIVABLE_PAYABLE = ('asset_receivable', 'liability_payable')
INVOICE_TYPES = ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')
# How far back the duplicate search looks (documents and payments).
DUPLICATE_DAYS = 365


class AccountReview(models.AbstractModel):
    """Review menu: the lists of entries and items that need a look, and
    the Review Overview screen counting them. Each check has a key; its
    rule (model and domain, worked out when it is opened) is in one place,
    so the menu and the overview always agree."""
    _name = 'account.review'
    _description = 'Accounting Review'

    # ------------------------------------------------------------------
    # The checks
    # ------------------------------------------------------------------
    def _checks(self):
        """Checks in menu order: key, section, label, help, group, model,
        method giving the domain, amount field (optional), list setup."""
        accountant, reader = 'account.group_account_user', 'account.group_account_readonly'
        return [
            ('back_in_draft', 'to_review', self.env._("Back in Draft"),
             self.env._("Entries posted once, now back in draft."), reader,
             'account.move', '_domain_back_in_draft', 'amount_total_signed', {'view': 'move'}),
            ('payments_unmatched', 'to_review', self.env._("Payments Not Matched"),
             self.env._("Payments still waiting on the outstanding receipts / payments accounts."), accountant,
             'account.move.line', '_domain_payments_unmatched', 'amount_residual', {'group_by': 'journal_id'}),
            ('bank_suspense', 'to_review', self.env._("Bank Suspense Items"),
             self.env._("Bank lines booked to the suspense account, not reconciled yet."), accountant,
             'account.move.line', '_domain_bank_suspense', 'balance', {'group_by': 'journal_id'}),
            ('no_partner', 'to_review', self.env._("Items Without a Partner"),
             self.env._("Receivable and payable items without a partner."), reader,
             'account.move.line', '_domain_no_partner', 'balance', {'group_by': 'account_id'}),
            ('duplicates', 'health', self.env._("Possible Duplicates"),
             self.env._("Bills with the same vendor reference; invoices or payments with the same partner, "
               "amount and date."), accountant,
             'account.move', '_domain_duplicates', None, {'view': 'move', 'group_by': 'partner_id'}),
            ('unusual_bills', 'health', self.env._("Unusual Bills"),
             self.env._("Draft bills far from the vendor's usual amount or date."), accountant,
             'account.move', '_domain_unusual_bills', None, {'view': 'bill'}),
            ('negative_cash', 'health', self.env._("Bank / Cash Below Zero"),
             self.env._("Bank and cash journals with a negative balance today."), reader,
             'account.journal', '_domain_negative_cash', None, {'view': 'journal'}),
            ('depreciation_unposted', 'health', self.env._("Depreciation Not Posted"),
             self.env._("Depreciation lines due without an entry."), accountant,
             'account.asset.depreciation.line', '_domain_depreciation_unposted', 'amount',
             {'view': 'depreciation'}),
            ('lines_without_tax', 'health', self.env._("Lines Without Tax"),
             self.env._("Posted invoice and bill lines without a tax although their product or account has one."), reader,
             'account.move.line', '_domain_lines_without_tax', None, {'group_by': 'move_id'}),
            ('manual_pl', 'control', self.env._("Manual Entries on P&L"),
             self.env._("Hand-made miscellaneous entries on income or expense accounts."), reader,
             'account.move.line', '_domain_manual_pl', 'balance', {'group_by': 'account_id'}),
            ('unsecured', 'control', self.env._("Unsecured Entries"),
             self.env._("Posted entries not locked by the hash yet."), reader,
             'account.move', '_domain_unsecured', None, {'view': 'move'}),
        ]

    def _check(self, key):
        for check in self._checks():
            if check[0] == key:
                return check
        raise UserError(_("Unknown review check: %s", key))

    def _companies(self):
        return self.env.companies

    def _company_domain(self, field='company_id'):
        return [(field, 'in', self._companies().ids)]

    # ------------------------------------------------------------------
    # Rules
    # ------------------------------------------------------------------
    def _domain_back_in_draft(self):
        return self._company_domain() + [('state', '=', 'draft'), ('posted_before', '=', True)]

    def _cash_journals(self, types=('bank', 'cash')):
        return self.env['account.journal'].search(
            self._company_domain() + [('type', 'in', list(types))])

    def _outstanding_accounts(self):
        journals = self._cash_journals()
        lines = journals.inbound_payment_method_line_ids | journals.outbound_payment_method_line_ids
        return lines.payment_account_id

    def _domain_payments_unmatched(self):
        return self._company_domain() + [
            ('account_id', 'in', self._outstanding_accounts().ids),
            ('parent_state', '=', 'posted'), ('reconciled', '=', False)]

    def _domain_bank_suspense(self):
        suspense = self._cash_journals(('bank', 'cash', 'credit')).suspense_account_id
        return self._company_domain() + [
            ('account_id', 'in', suspense.ids), ('parent_state', '=', 'posted')]

    def _domain_no_partner(self):
        return self._company_domain() + [
            ('parent_state', '=', 'posted'), ('partner_id', '=', False),
            ('account_id.account_type', 'in', RECEIVABLE_PAYABLE)]

    def _domain_duplicates(self):
        """Bills sharing a vendor reference (core's duplicate check), and
        documents or payments of the last year with the same partner,
        amount and date."""
        since = fields.Date.context_today(self) - timedelta(days=DUPLICATE_DAYS)
        Move = self.env['account.move']
        base = self._company_domain() + [('state', '!=', 'cancel'), ('date', '>=', since)]
        bills = Move.search(base + [('move_type', 'in', ('in_invoice', 'in_refund')), ('ref', '!=', False)])
        found = bills.filtered('duplicated_ref_ids')
        for group in Move._read_group(
                base + [('move_type', 'in', INVOICE_TYPES), ('partner_id', '!=', False)],
                ['move_type', 'partner_id', 'invoice_date:day', 'amount_total'], ['id:recordset'],
                having=[('__count', '>', 1)]):
            found |= group[-1]
        Payment = self.env['account.payment']
        for group in Payment._read_group(
                self._company_domain() + [('state', 'not in', ('canceled', 'rejected')),
                                          ('date', '>=', since), ('partner_id', '!=', False)],
                ['payment_type', 'partner_id', 'date:day', 'amount'], ['id:recordset'],
                having=[('__count', '>', 1)]):
            found |= group[-1].move_id
        return [('id', 'in', found.ids)]

    def _domain_unusual_bills(self):
        drafts = self.env['account.move'].search(self._company_domain() + [
            ('state', '=', 'draft'), ('move_type', 'in', ('in_invoice', 'in_refund'))])
        unusual = drafts.filtered(lambda m: m.abnormal_amount_warning or m.abnormal_date_warning)
        return [('id', 'in', unusual.ids)]

    def _negative_journals(self):
        journals = self._cash_journals().filtered('default_account_id')
        balances = dict(self.env['account.move.line']._read_group(
            [('account_id', 'in', journals.default_account_id.ids), ('parent_state', '=', 'posted')],
            ['account_id'], ['balance:sum']))
        return journals.filtered(lambda j: j.company_id.currency_id.compare_amounts(
            balances.get(j.default_account_id, 0.0), 0.0) < 0)

    def _domain_negative_cash(self):
        return [('id', 'in', self._negative_journals().ids)]

    def _domain_depreciation_unposted(self):
        return [('asset_id.company_id', 'in', self._companies().ids), ('asset_id.state', '=', 'open'),
                ('move_id', '=', False), ('depreciation_date', '<=', fields.Date.context_today(self))]

    def _domain_lines_without_tax(self):
        """Lines left without a tax while their product (customer or vendor
        taxes) or their account has a default tax: likely removed by
        mistake. Lines that are untaxed by nature are not listed."""
        return self._company_domain() + [
            ('parent_state', '=', 'posted'), ('display_type', '=', 'product'), ('tax_ids', '=', False),
            '|',
            '&', ('move_id.move_type', 'in', ('out_invoice', 'out_refund')),
            '|', ('product_id.taxes_id', '!=', False), ('account_id.tax_ids', '!=', False),
            '&', ('move_id.move_type', 'in', ('in_invoice', 'in_refund')),
            '|', ('product_id.supplier_taxes_id', '!=', False), ('account_id.tax_ids', '!=', False)]

    def _automatic_moves(self):
        """Entries the kit or core create by themselves: depreciation, FX
        revaluation, tax and year-end closing."""
        Move = self.env['account.move']
        moves = Move.search(self._company_domain() + [
            '|', ('asset_depreciation_ids', '!=', False), ('fx_revalued_as_of', '!=', False)])
        moves |= self.env['account.tax.period'].sudo().search(self._company_domain()).move_id
        moves |= self.env['kit.fiscal.year'].sudo().search(self._company_domain()).closing_move_id
        return moves

    def _domain_manual_pl(self):
        companies = self._companies()
        system_journals = companies.currency_exchange_journal_id | companies.tax_cash_basis_journal_id
        return self._company_domain() + [
            ('parent_state', '=', 'posted'), ('journal_id.type', '=', 'general'),
            ('move_id.move_type', '=', 'entry'), ('move_id.origin_payment_id', '=', False),
            ('move_id.statement_line_id', '=', False),
            ('journal_id', 'not in', system_journals.ids),
            ('move_id', 'not in', self._automatic_moves().ids),
            ('account_id.internal_group', 'in', ('income', 'expense'))]

    def _domain_unsecured(self):
        return self._company_domain() + [('state', '=', 'posted'), ('secured', '=', False)]

    # ------------------------------------------------------------------
    # Menus and overview
    # ------------------------------------------------------------------
    def _allowed(self, group):
        return self.env.user.has_group(group)

    @api.model
    def action_open_check(self, key):
        """Window action listing the records of a check (menus and cards)."""
        key, _section, name, help_text, group, model, method, _amount, setup = self._check(key)
        if not self._allowed(group):
            raise AccessError(_("You are not allowed to open %s.", name))
        domain = getattr(self, method)()
        view = setup.get('view')
        views = [(False, 'list'), (False, 'form')]
        context = {'create': False}
        search_view = False
        if view == 'move':
            views = [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')]
        elif view == 'bill':
            views = [(self.env.ref('account.view_in_invoice_bill_tree').id, 'list'), (False, 'form')]
        elif view == 'journal':
            views = [(False, 'list'), (False, 'form')]
        elif view == 'depreciation':
            views = [(self.env.ref('base_accounting_kit.account_asset_depreciation_line_view_calendar_list').id, 'list')]
            context['search_default_group_month'] = 1
            search_view = 'base_accounting_kit.account_asset_depreciation_line_view_calendar_search'
        else:
            views = [(self.env.ref('account.view_move_line_tree').id, 'list'), (False, 'form')]
        if setup.get('group_by'):
            context['group_by'] = setup['group_by']
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': model,
            'views': views, 'domain': domain, 'context': context, 'target': 'current',
            'search_view_id': [self.env.ref(search_view).id, 'search'] if search_view else False,
            'help': '<p class="o_view_nocontent_smiling_face">%s</p><p>%s</p>' % (
                _("Nothing to review"), help_text),
        }

    @api.model
    def action_integrity_check(self):
        """Core's hash integrity report of the current company (managers)."""
        if not self._allowed('account.group_account_manager'):
            raise AccessError(_("Only accounting managers can run the data integrity check."))
        return self.env.company._action_check_hash_integrity()

    @api.model
    def get_overview(self):
        """Cards of the Review Overview: the To Review and Health Checks
        lists the user may open, with their count and amount."""
        sections = {'to_review': _("To Review"), 'health': _("Health Checks")}
        currency = self.env.company.currency_id
        result = []
        for key, section, name, help_text, group, model, method, amount_field, _setup in self._checks():
            if section not in sections or not self._allowed(group):
                continue
            Model = self.env[model]
            if not Model.has_access('read'):
                continue
            domain = getattr(self, method)()
            count = Model.search_count(domain)
            amount = False
            if amount_field and count:
                total = Model._read_group(domain, [], ['%s:sum' % amount_field])[0][0] or 0.0
                amount = currency.round(total)
            result.append({'key': key, 'section': section, 'section_name': sections[section],
                           'name': name, 'help': help_text, 'count': count, 'amount': amount})
        return {'cards': result, 'currency_id': currency.id}
