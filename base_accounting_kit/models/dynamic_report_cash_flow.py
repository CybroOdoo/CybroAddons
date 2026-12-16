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
from collections import defaultdict
from datetime import timedelta

from odoo import _, models

from .report_company import get_report_branches

ACTIVITIES = ('operating', 'investing', 'financing')

# Activity of an account by its type, when no cash flow tag or Cash Flow
# type is set on it.
TYPE_ACTIVITY = {
    'asset_fixed': 'investing',
    'asset_non_current': 'investing',
    'equity': 'financing',
    'equity_unaffected': 'financing',
    'liability_non_current': 'financing',
}

# Core cash flow tags (account module data) and the kit's own Cash Flow
# type (account.financial.report records), checked in this order.
TAG_ACTIVITY = (('account.account_tag_operating', 'operating'),
                ('account.account_tag_investing', 'investing'),
                ('account.account_tag_financing', 'financing'))
KIT_TYPE_ACTIVITY = (
    ('base_accounting_kit.account_financial_report_operation0', 'operating'),
    ('base_accounting_kit.account_financial_report_investing_activity0', 'investing'),
    ('base_accounting_kit.account_financial_report_financing_activity1', 'financing'))

# Matching steps followed from a cash movement to the account it settles.
MAX_STEPS = 3


class DynamicCashFlow(models.AbstractModel):
    """Cash Flow Statement from the movements of the bank and
    cash accounts: each movement goes to the account on the other side of
    its entry; through a matching account (outstanding receipts / payments,
    suspense, transfer) the matchings are followed to the entry it settles.
    Activities from the account's cash flow tag, Cash Flow type or type.
    Opening cash + net change = closing cash (the cash accounts' balance).
    "Show what was paid": receivables / payables are followed to the
    invoices, split over their lines (direct method)."""
    _name = 'account.dynamic.report.cash_flow'
    _inherit = 'account.dynamic.report'
    _description = 'Cash Flow Statement'

    _filters = ('date', 'comparison', 'target_move', 'journals')
    _comparison = True
    _columns_by = True

    def _report_title(self):
        return _("Cash Flow Statement")

    def _option_defs(self):
        return [
            {'key': 'outstanding_as_cash',
             'label': _("Payments not yet on a statement count as cash"),
             'type': 'bool', 'default': False},
            {'key': 'show_paid', 'label': _("Show what was paid"),
             'type': 'bool', 'default': False},
        ]

    # ------------------------------------------------------------------
    # Accounts
    # ------------------------------------------------------------------
    def _companies(self, options):
        return get_report_branches(self.env['res.company'].browse(options['company_id']))

    def _cash_accounts(self, options):
        """Bank and cash accounts; with the option, also the outstanding
        receipts / payments accounts of the bank and cash journals."""
        companies = self._companies(options)
        accounts = self.env['account.account'].search([
            ('company_ids', 'in', companies.ids), ('account_type', '=', 'asset_cash')])
        if options.get('outstanding_as_cash'):
            journals = self.env['account.journal'].search([
                ('company_id', 'in', companies.ids), ('type', 'in', ('bank', 'cash'))])
            methods = journals.inbound_payment_method_line_ids | journals.outbound_payment_method_line_ids
            accounts |= methods.payment_account_id
        return accounts

    def _activity_map(self, accounts):
        """{account: activity} from the core cash flow tag, else the kit's
        Cash Flow type, else the account type (operating by default)."""
        tags = {self.env.ref(xmlid, raise_if_not_found=False): activity
                for xmlid, activity in TAG_ACTIVITY}
        kit_types = {self.env.ref(xmlid, raise_if_not_found=False): activity
                     for xmlid, activity in KIT_TYPE_ACTIVITY}
        result = {}
        for account in accounts:
            activity = next((act for tag, act in tags.items()
                             if tag and tag in account.tag_ids), None)
            if not activity and account.cash_flow_type:
                activity = kit_types.get(account.cash_flow_type)
            result[account] = activity or TYPE_ACTIVITY.get(account.account_type, 'operating')
        return result

    # ------------------------------------------------------------------
    # Cash movements
    # ------------------------------------------------------------------
    def _cash_line_domain(self, options, cash_accounts):
        domain = [('account_id', 'in', cash_accounts.ids),
                  ('company_id', 'in', self._companies(options).ids),
                  ('parent_state', 'in', self._states(options))]
        if options['journal_ids']:
            domain.append(('journal_id', 'in', options['journal_ids']))
        return domain

    def _cash_balance(self, options, cash_accounts, date, before=False):
        """Balance of the cash accounts up to ``date`` (before it when
        ``before``)."""
        if not date:
            return 0.0
        domain = self._cash_line_domain(options, cash_accounts) + [
            ('date', '<' if before else '<=', date)]
        groups = self.env['account.move.line']._read_group(domain, [], ['balance:sum'])
        return groups[0][0] or 0.0

    def _follow(self, contributions, cash_accounts, show_paid, period):
        """Move each contribution ``(line, amount)`` from a matching account
        to the entries its line is matched with, spread over their other
        lines by amount; up to MAX_STEPS steps. Receivables / payables are
        followed only with ``show_paid`` (to the invoice lines). A part not
        matched stays on its line, so does a transfer whose other cash side
        is outside ``period`` (money in transit). Returns the final
        ``(line, amount)``."""
        Line = self.env['account.move.line']
        date_from, date_to = period

        def followable(line):
            return line.account_id.reconcile and line.account_id not in cash_accounts \
                and (show_paid or line.account_id.account_type
                     not in ('asset_receivable', 'liability_payable'))

        def outside(target):
            return target.account_id in cash_accounts and (
                target.date > date_to or (date_from and target.date < date_from))
        done = []
        for _step in range(MAX_STEPS):
            to_follow = []
            for contribution in contributions:
                (to_follow if followable(contribution[0]) else done).append(contribution)
            if not to_follow:
                return done
            lines = Line.concat([line for line, _amount in to_follow])
            partials = lines.matched_debit_ids | lines.matched_credit_ids
            ((partials.debit_move_id | partials.credit_move_id).move_id.line_ids).fetch(
                ['account_id', 'balance', 'date'])
            contributions = []
            for line, amount in to_follow:
                total = abs(line.balance)
                rest = amount
                for partial in line.matched_debit_ids | line.matched_credit_ids:
                    other = partial.debit_move_id if partial.credit_move_id == line \
                        else partial.credit_move_id
                    targets = other.move_id.line_ids.filtered(
                        lambda l, acc=other.account_id: l.account_id != acc)
                    weight = sum(targets.mapped('balance'))
                    if not total or not targets or not weight \
                            or any(outside(t) for t in targets):
                        continue
                    share = amount * partial.amount / total
                    contributions += [(target, share * target.balance / weight)
                                      for target in targets]
                    rest -= share
                if not line.company_currency_id.is_zero(rest):
                    done.append((line, rest))
        return done + contributions

    def _flows(self, options, date_from, date_to):
        """Cash flows of a period: ``{(activity, direction, account_id):
        amount}`` (direction ``in`` / ``out``), opening and closing cash."""
        cash_accounts = self._cash_accounts(options)
        Line = self.env['account.move.line']
        domain = self._cash_line_domain(options, cash_accounts) + [('date', '<=', date_to)]
        if date_from:
            domain.append(('date', '>=', date_from))
        moves = Line.search(domain).move_id
        others = moves.line_ids.filtered(lambda l: l.account_id not in cash_accounts
                                         and l.parent_state in self._states(options))
        # each line on the other side brings in what its entry moved in cash
        final = self._follow([(line, -line.balance) for line in others],
                             cash_accounts, options.get('show_paid'), (date_from, date_to))
        flows = defaultdict(float)
        accounts = Line.concat([line for line, _amount in final]).account_id
        activity = self._activity_map(accounts)
        for line, amount in final:
            if line.account_id in cash_accounts:
                continue  # transfer between cash accounts
            direction = 'in' if amount > 0 else 'out'
            flows[(activity[line.account_id], direction, line.account_id.id)] += amount
        opening = self._cash_balance(options, cash_accounts, date_from, before=True)
        closing = self._cash_balance(options, cash_accounts, date_to)
        return {'flows': flows, 'opening': opening, 'closing': closing}

    # ------------------------------------------------------------------
    # Periods and figures
    # ------------------------------------------------------------------
    def _periods(self, options):
        """The report period and the comparison periods or the columns by
        period: ``[(date_from, date_to)]``, the report period first."""
        extra = self._kit_period_columns(self.env.company, options) or \
            self._comparison_periods(self.env.company, options)
        return [(options['date_from'], options['date_to'])] + \
            [(date_from, date_to) for date_from, date_to, _label in extra]

    def _figures(self, options):
        return [self._flows(options, date_from, date_to)
                for date_from, date_to in self._periods(options)]

    @staticmethod
    def _values(figures, key):
        """Amount of ``key`` in each period: ``('opening',)``,
        ``('closing',)``, ``('net',)``, ``('activity', act)``,
        ``('direction', act, dir)`` or ``('account', act, dir, id)``."""
        values = []
        for fig in figures:
            flows = fig['flows']
            if key[0] in ('opening', 'closing'):
                values.append(fig[key[0]])
            elif key[0] == 'net':
                values.append(sum(flows.values()))
            elif key[0] == 'activity':
                values.append(sum(v for k, v in flows.items() if k[0] == key[1]))
            elif key[0] == 'direction':
                values.append(sum(v for k, v in flows.items() if k[:2] == key[1:]))
            elif key[0] == 'difference':
                values.append(fig['closing'] - fig['opening'] - sum(flows.values()))
            else:
                values.append(flows.get(key[1:], 0.0))
        return values

    def _columns(self, options):
        if options['columns_by']:
            return self._kit_period_column_defs(
                self._kit_period_columns(self.env.company, options)) + [
                {'name': _("Total"), 'type': 'monetary'}]
        columns = [{'name': _("Balance"), 'type': 'monetary'}]
        periods = self._comparison_periods(self.env.company, options)
        columns += [{'name': label, 'type': 'monetary'} for _f, _t, label in periods]
        if periods:
            columns.append({'name': _("Variance"), 'type': 'monetary'})
        return columns

    @staticmethod
    def _line_columns(options, values):
        """Report period first in ``values``: by period, the periods then
        the whole period; else the period, the comparisons and the
        variance."""
        if options['columns_by']:
            return values[1:] + values[:1]
        if len(values) > 1:
            return values + [values[0] - values[1]]
        return values

    def _activity_labels(self):
        return {'operating': _("Operating Activities"),
                'investing': _("Investing Activities"),
                'financing': _("Financing Activities")}

    def _lines(self, options):
        figures = self._figures(options)
        cols = len(self._columns(options))
        labels = self._activity_labels()

        def line(line_id, name, key, **extra):
            return dict({'id': line_id, 'name': name, 'level': extra.pop('level', 0),
                         'columns': self._line_columns(options, self._values(figures, key))},
                        **extra)
        lines = [line('opening', _("Opening Cash Balance"), ('opening',), **{'class': 'section'})]
        for act in ACTIVITIES:
            lines.append({'id': 'activity_%s' % act, 'name': labels[act], 'level': 0,
                          'columns': [''] * cols, 'class': 'main'})
            for direction, name in (('in', _("Cash In")), ('out', _("Cash Out"))):
                has_accounts = any(k[:2] == (act, direction) for fig in figures for k in fig['flows'])
                lines.append(line('%s_%s' % (direction, act), name, ('direction', act, direction),
                                  level=1, unfoldable=has_accounts))
            lines.append(line('total_%s' % act, _("Net Cash from %s", labels[act]),
                              ('activity', act), level=1))
        lines.append(line('net', _("Net Change in Cash"), ('net',), **{'class': 'section'}))
        currency = self.env.company.currency_id
        if any(not currency.is_zero(v) for v in self._values(figures, ('difference',))):
            lines.append(line('difference', _("Difference (not explained by the movements)"),
                              ('difference',)))
        lines.append(line('closing', _("Closing Cash Balance"), ('closing',), **{'class': 'total'}))
        return lines

    @staticmethod
    def _is_direction(line_id):
        parts = line_id.split('_')
        return len(parts) == 2 and parts[0] in ('in', 'out') and parts[1] in ACTIVITIES

    def _child_lines(self, options, line_id):
        return self._child_lines_many(options, [line_id]).get(line_id, [])

    def _child_lines_many(self, options, line_ids):
        """All the unfolded Cash In / Cash Out lines from one computation
."""
        wanted = [line_id for line_id in line_ids if self._is_direction(line_id)]
        figures = self._figures(options) if wanted else None
        return {line_id: self._account_rows(options, line_id, figures) if line_id in wanted else []
                for line_id in line_ids}

    def _account_rows(self, options, line_id, figures):
        direction, act = line_id.split('_')
        account_ids = sorted({k[2] for fig in figures for k in fig['flows']
                              if k[:2] == (act, direction)})
        accounts = self.env['account.account'].browse(account_ids)
        show_paid = options.get('show_paid')
        suspense = self.env['account.journal'].search([
            ('company_id', 'in', self._companies(options).ids),
            ('type', 'in', ('bank', 'cash'))]).suspense_account_id
        result = []
        for account in accounts.sorted(lambda a: a.code or ''):
            name = account.display_name
            if account.account_type in ('asset_receivable', 'liability_payable'):
                if show_paid:
                    name = _("%s (not matched to invoices)", name)
            elif account.reconcile or account in suspense:
                # suspense / transfer / outstanding: bank lines not matched yet
                name = _("%s (not matched yet)", name)
            result.append({
                'id': 'account_%s_%s_%s' % (direction, act, account.id),
                'name': name, 'level': 2, 'parent_id': line_id,
                'columns': self._line_columns(options, self._values(
                    figures, ('account', act, direction, account.id))),
            })
        return result

    def _line_action(self, options, line_id):
        """An account opens its General Ledger for the same period."""
        if not line_id.startswith('account_'):
            return False
        account = self.env['account.account'].browse(int(line_id.split('_')[3])).exists()
        return account and self._kit_ledger_action(options, account, False)
