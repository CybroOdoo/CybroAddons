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
"""Customer / Vendor Balance Statement: the statement sent to a partner.

Two layouts for a date range: the balance brought forward, every invoice,
credit note and payment with a running balance and the balance at the end
of the period; or the unpaid documents only. Then the age of what is still
open (as of the end of the period) and, for customers, the company's bank
accounts to pay to. Posted entries of the report company and its branches,
on the receivable (customers) or payable (vendors) accounts."""
from odoo import _, fields, models
from odoo.tools.misc import format_date

from .dynamic_report_followup import AGE_BUCKETS
from .report_company import get_report_branches

ACCOUNT_TYPES = {'customer': 'asset_receivable', 'vendor': 'liability_payable'}


class DynamicBalanceStatement(models.AbstractModel):
    _name = 'account.dynamic.report.balance_statement'
    _inherit = 'account.dynamic.report'
    _description = 'Balance Statement'

    _filters = ('date', 'partners')

    def _report_title(self):
        return _("Vendor Balance Statement") \
            if self.env.context.get('statement_partner_type') == 'vendor' \
            else _("Customer Balance Statement")

    def _option_defs(self):
        return [
            {'key': 'partner_type', 'label': _("Statement of"), 'type': 'select',
             'default': 'customer',
             'values': {'customer': _("Customers"), 'vendor': _("Vendors")}},
            {'key': 'statement_layout', 'label': _("Layout"), 'type': 'select',
             'default': 'activity',
             'values': {'activity': _("Balance brought forward"),
                        'unpaid': _("Unpaid only")}},
            {'key': 'show_ageing', 'label': _("Ageing"), 'type': 'bool', 'default': True},
            {'key': 'show_bank', 'label': _("Bank Accounts to Pay To"), 'type': 'bool',
             'default': True},
            {'key': 'partner_language', 'label': _("Export in the Partner's Language"),
             'type': 'bool', 'default': True},
        ]

    def _normalize_options(self, options):
        res = super()._normalize_options(options)
        # statements are per customer / vendor company, not per contact
        res['partner_ids'] = list(dict.fromkeys(
            self.env['res.partner'].browse(res['partner_ids']).commercial_partner_id.ids))
        # one partner: its statement is shown unfolded
        if len(res['partner_ids']) == 1:
            line = 'partner_%s' % res['partner_ids'][0]
            if line not in res['unfolded']:
                res['unfolded'].append(line)
        return res

    def _company_env(self, options):
        return super()._company_env(options).with_context(
            statement_partner_type=options['partner_type'])

    def _export_table(self, options):
        """PDF / XLSX / CSV of one partner in the partner's language."""
        options = self._normalize_options(options)
        partner = self.env['res.partner'].browse(options['partner_ids'])
        if options['partner_language'] and len(partner) == 1 and partner.lang:
            return super(DynamicBalanceStatement, self.with_context(lang=partner.lang))._export_table(options)
        return super()._export_table(options)

    def _columns(self, options):
        # the due date is in the line text: a date column wraps on a page
        if options['statement_layout'] == 'unpaid':
            return [{'name': _("Amount"), 'type': 'monetary'},
                    {'name': _("Still to Pay"), 'type': 'monetary'},
                    {'name': _("Days Overdue"), 'type': 'text'}]
        return [{'name': _("Charges"), 'type': 'monetary'},
                {'name': _("Payments & Credits"), 'type': 'monetary'},
                {'name': _("Balance"), 'type': 'monetary'}]

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _ageing_day(self, options):
        """Day the age of open amounts is counted on: the end of the period,
        or today when the period ends later."""
        return min(options['date_to'], fields.Date.context_today(self))

    @staticmethod
    def _long_date(env, day):
        return format_date(env, day, date_format='d MMMM yyyy')

    def _sign(self, options):
        """Amounts the partner owes us (customer) / we owe (vendor) are
        positive."""
        return 1 if options['partner_type'] == 'customer' else -1

    def _base_domain(self, options):
        domain = [
            ('account_id.account_type', '=', ACCOUNT_TYPES[options['partner_type']]),
            ('parent_state', '=', 'posted'),
            ('company_id', 'in', get_report_branches(self.env.company).ids),
            ('partner_id', '!=', False),
        ]
        if options['partner_ids']:
            domain.append(('partner_id.commercial_partner_id', 'in', options['partner_ids']))
        return domain

    def _balances(self, options, domain):
        """{commercial partner id: signed balance} of the journal items."""
        groups = self.env['account.move.line']._read_group(
            self._base_domain(options) + domain, ['partner_id'], ['balance:sum'])
        result = {}
        for partner, balance in groups:
            key = partner.commercial_partner_id.id
            result[key] = result.get(key, 0.0) + self._sign(options) * balance
        return result

    def _items(self, options, partner):
        """Journal items of one partner in the period (activity) or still
        open at its end (unpaid), oldest first."""
        domain = self._base_domain(dict(options, partner_ids=partner.ids))
        date_to = fields.Date.to_string(options['date_to'])
        if options['statement_layout'] == 'unpaid':
            domain += [('date', '<=', date_to), ('reconciled', '=', False),
                       ('amount_residual', '!=', 0)]
        else:
            domain += [('date', '>=', fields.Date.to_string(options['date_from'])),
                       ('date', '<=', date_to)]
        return self.env['account.move.line'].search(domain, order='date, move_name, id')

    def _partners(self, options):
        """Partners of the statement: the chosen ones, else those with a
        balance or an entry in the period."""
        if options['partner_ids']:
            return self.env['res.partner'].browse(options['partner_ids']).sorted(
                lambda p: (p.name or '').lower())
        date_to = fields.Date.to_string(options['date_to'])
        ids = set(self._balances(options, [('date', '<=', date_to)])) | set(
            self._balances(options, [('date', '>=', fields.Date.to_string(options['date_from'])),
                                     ('date', '<=', date_to)]))
        return self.env['res.partner'].browse(ids).sorted(lambda p: (p.name or '').lower())

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------
    def _lines(self, options):
        date_from = fields.Date.to_string(options['date_from'])
        date_to = fields.Date.to_string(options['date_to'])
        partners = self._partners(options)
        closing = self._balances(options, [('date', '<=', date_to)])
        lines, total = [], [0.0, 0.0, 0.0]
        if options['statement_layout'] == 'unpaid':
            for partner in partners:
                items = self._items(options, partner)
                amount = sum(item.amount_residual for item in items) * self._sign(options)
                original = sum(item.balance for item in items) * self._sign(options)
                total = [total[0] + original, total[1] + amount, 0.0]
                lines.append({'id': 'partner_%s' % partner.id, 'name': partner.name, 'level': 0,
                              'columns': [original, amount, ''], 'unfoldable': True})
            if len(partners) > 1:
                lines.append({'id': 'total', 'name': _("Total"), 'level': 0, 'class': 'total',
                              'columns': [total[0], total[1], '']})
            return lines
        opening = self._balances(options, [('date', '<', date_from)])
        moves = self.env['account.move.line']._read_group(
            self._base_domain(options) + [('date', '>=', date_from), ('date', '<=', date_to)],
            ['partner_id'], ['debit:sum', 'credit:sum'])
        charges, credits = {}, {}
        for partner, debit, credit in moves:
            key = partner.commercial_partner_id.id
            plus, minus = (debit, credit) if self._sign(options) > 0 else (credit, debit)
            charges[key] = charges.get(key, 0.0) + plus
            credits[key] = credits.get(key, 0.0) + minus
        for partner in partners:
            row = [charges.get(partner.id, 0.0), credits.get(partner.id, 0.0),
                   closing.get(partner.id, 0.0)]
            total = [a + b for a, b in zip(total, row)]
            lines.append({'id': 'partner_%s' % partner.id, 'name': partner.name, 'level': 0,
                          'columns': row, 'unfoldable': True})
        if len(partners) > 1:
            lines.append({'id': 'total', 'name': _("Total"), 'level': 0, 'class': 'total',
                          'columns': total})
        return lines

    def _child_lines(self, options, line_id):
        if not line_id.startswith('partner_'):
            return []
        partner = self.env['res.partner'].browse(int(line_id.split('_')[1])).exists()
        if not partner:
            return []
        sign = self._sign(options)
        line = lambda key, name, columns, **extra: dict(
            {'id': '%s_%s' % (key, partner.id), 'name': name, 'level': 1,
             'parent_id': line_id, 'columns': columns}, **extra)
        children = []
        items = self._items(options, partner)
        today = self._ageing_day(options)
        if options['statement_layout'] == 'unpaid':
            for item in items:
                due = item.date_maturity or item.date
                late = (today - due).days
                children.append({
                    'id': 'aml_%s' % item.id, 'name': self._item_name(item, due), 'level': 1,
                    'parent_id': line_id,
                    'columns': [sign * item.balance, sign * item.amount_residual,
                                str(late) if late > 0 else ''],
                })
            children.append(line('due', _("Total still to pay"), [
                '', sign * sum(items.mapped('amount_residual')), ''], **{'class': 'section'}))
        else:
            date_from = fields.Date.to_string(options['date_from'])
            running = self._balances(dict(options, partner_ids=partner.ids),
                                     [('date', '<', date_from)]).get(partner.id, 0.0)
            children.append(line('opening', _("Balance brought forward"), ['', '', running]))
            for item in items:
                amount = sign * item.balance
                running += amount
                children.append({
                    'id': 'aml_%s' % item.id, 'name': self._item_name(item, item.date_maturity),
                    'level': 1, 'parent_id': line_id,
                    'columns': [amount if amount > 0 else '', -amount if amount < 0 else '', running],
                })
            children.append(line('closing', _("Balance at %s", self._long_date(self.env, options['date_to'])),
                                 ['', '', running], **{'class': 'section'}))
        if options['show_ageing']:
            children += self._ageing_lines(options, partner, line_id)
        if options['show_bank'] and options['partner_type'] == 'customer':
            children += self._bank_lines(partner, line_id)
        return children

    def _item_name(self, item, due=None):
        """Date, number, label and the due date of an invoice line."""
        label = item.name if item.name and item.name != item.move_name else ''
        return ' · '.join(filter(None, [
            fields.Date.to_string(item.date), item.move_name, label or item.ref or '',
            due and due != item.date and self.env._("due %s", fields.Date.to_string(due))]))

    def _ageing_lines(self, options, partner, line_id):
        """What is still open at the end of the period, by days past due."""
        open_items = self._items(dict(options, statement_layout='unpaid'), partner)
        labels = self.env['account.dynamic.report.followup']._age_labels()
        report = self.env['account.dynamic.report.followup']
        day = self._ageing_day(options)
        amounts = [0.0] * len(AGE_BUCKETS)
        for item in open_items:
            due = item.date_maturity or item.date
            amounts[report._bucket_index((day - due).days)] += \
                self._sign(options) * item.amount_residual
        lines = [{'id': 'ageing_%s' % partner.id,
                  'name': _("Ageing of the open amount on %s", self._long_date(self.env, day)),
                  'level': 1, 'parent_id': line_id, 'columns': ['', '', ''],
                  'class': 'section'}]
        # the amount column: Balance (activity) or Still to Pay (unpaid)
        index = 1 if options['statement_layout'] == 'unpaid' else 2
        for (key, _limit), amount in zip(AGE_BUCKETS, amounts):
            name = labels[key] if key == 'not_due' else _("%s days", labels[key])
            columns = ['', '', '']
            columns[index] = amount
            lines.append({'id': 'age_%s_%s' % (key, partner.id), 'name': name, 'level': 2,
                          'parent_id': line_id, 'columns': columns})
        return lines

    def _bank_lines(self, partner, line_id):
        """The company's bank accounts, for the customer to pay to."""
        banks = self.env.company.partner_id.bank_ids
        if not banks:
            return []
        lines = [{'id': 'bank_%s' % partner.id, 'name': _("Please pay to"), 'level': 1,
                  'parent_id': line_id, 'columns': ['', '', ''], 'class': 'section'}]
        for bank in banks:
            # Odoo 20 bank accounts: account_number, bank_name, bank_bic
            parts = [bank.bank_name, bank.account_number,
                     bank.bank_bic and _("BIC %s", bank.bank_bic)]
            lines.append({'id': 'bank_%s_%s' % (bank.id, partner.id),
                          'name': ' · '.join(filter(None, parts)), 'level': 2,
                          'parent_id': line_id, 'columns': ['', '', '']})
        return lines

    def _line_action(self, options, line_id):
        if line_id.startswith('aml_'):
            return self._open_journal_item(line_id)
        if line_id.startswith('partner_'):
            partner = self.env['res.partner'].browse(int(line_id.split('_')[1])).exists()
            return partner and {'type': 'ir.actions.act_window', 'res_model': 'res.partner',
                                'res_id': partner.id, 'views': [(False, 'form')],
                                'target': 'current'}
        return False
