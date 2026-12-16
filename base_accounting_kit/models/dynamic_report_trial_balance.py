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
from odoo import _, fields, models

from .report_company import get_report_branches


class DynamicTrialBalance(models.AbstractModel):
    """Trial Balance: figures from ``report_trial_balance._get_accounts``
    (opening balances per fiscal year, Result Brought Forward), journal
    items of an account from the General Ledger computation."""
    _name = 'account.dynamic.report.trial_balance'
    _inherit = 'account.dynamic.report'
    _description = 'Trial Balance'

    _filters = ('date', 'comparison', 'target_move', 'journals')
    _comparison = True
    _columns_by = True

    def _report_title(self):
        return _("Trial Balance")

    def _option_defs(self):
        return [{'key': 'display_account', 'label': _("Display Accounts"),
                 'type': 'select', 'default': 'movement',
                 'values': {'movement': _("With movements"),
                            'all': _("All accounts"),
                            'not_zero': _("With balance not equal to 0")}},
                {'key': 'balance_side', 'label': _("Balances as Debit / Credit"),
                 'type': 'bool', 'default': False}]

    @staticmethod
    def _balance_sides(options):
        """Initial and end balances shown as a debit and a credit column (by
        their sign, positive figures) instead of one signed column. Not for
        the columns by month / quarter, which keep the signed balance."""
        return bool(options.get('balance_side')) and not options['columns_by']

    @staticmethod
    def _sides(amount):
        """[debit, credit] of a balance: debit minus credit, by its sign."""
        return [amount if amount > 0 else 0.0, -amount if amount < 0 else 0.0]

    def _columns(self, options):
        if options['columns_by']:
            # Initial Balance, then the balance at the end of each period
            # (each column is a trial balance; the last one the end balance)
            columns = self._kit_period_column_defs(
                self._kit_period_columns(self.env.company, options))
            for column in columns:
                # an amount opens the ledger from the start of the period
                column['date_from'] = fields.Date.to_string(options['date_from'])
            return [{'name': _("Initial Balance"), 'type': 'monetary'}] + columns
        if self._balance_sides(options):
            columns = [{'name': name, 'type': 'monetary'} for name in (
                _("Initial Debit"), _("Initial Credit"), _("Debit"),
                _("Credit"), _("End Debit"), _("End Credit"))]
        else:
            columns = [{'name': _("Initial Balance"), 'type': 'monetary'},
                       {'name': _("Debit"), 'type': 'monetary'},
                       {'name': _("Credit"), 'type': 'monetary'},
                       {'name': _("End Balance"), 'type': 'monetary'}]
        periods = self._comparison_periods(self.env.company, options)
        if periods:
            columns.append({'name': _("Balance"), 'type': 'monetary'})
            columns += [{'name': label, 'type': 'monetary'}
                        for _from, _to, label in periods]
            columns.append({'name': _("Variance"), 'type': 'monetary'})
        return columns

    def _accounts(self):
        return self.env['account.account'].search(
            self.env['account.account']._check_company_domain(
                self.env.company))

    def _with_compared_accounts(self, options, accounts, rows, compared):
        """Rows plus the accounts that moved only in a compared period, so
        that the earlier columns add up as well; in the accounts' order."""
        currency = self.env.company.currency_id
        shown = {row.get('id') for row in rows}
        moved = {key for period in compared for key, amount in period.items()
                 if key != 'rbf' and key not in shown and not currency.is_zero(amount)}
        if not moved:
            return rows
        report = self.env['report.base_accounting_kit.report_trial_balance']
        return [row for row in report.with_context(**self._report_context(options))
                ._get_accounts(accounts, 'all')
                if row.get('id') in shown | moved]

    def _report_accounts(self, options):
        """Accounts shown: those of the Accounts filter, if the report has
        one and accounts are chosen, else all of them."""
        accounts = self._accounts()
        if options.get('account_ids'):
            accounts = accounts.filtered(
                lambda a: a.id in options['account_ids'])
        return accounts

    def _display_account(self, options):
        """Accounts listed, from the Display Accounts option ("With
        movements" keeps the accounts with an opening balance)."""
        return options['display_account']

    def _compared_amount_key(self, options):
        """Figure the comparison periods show: the period's movement
        (``balance``), next to this period's Balance and the Variance."""
        return 'balance'

    def _lines(self, options):
        accounts = self._report_accounts(options)
        report = self.env['report.base_accounting_kit.report_trial_balance']
        display = self._display_account(options)
        rows = report.with_context(**self._report_context(options))\
            ._get_accounts(accounts, display)
        compared = []
        compared_key = self._compared_amount_key(options)
        by_period = self._kit_period_columns(self.env.company, options)
        for date_from, date_to, _label in by_period or self._comparison_periods(
                self.env.company, options):
            if by_period:
                # balance at the period end: from the report start, opening
                # balance included
                res = report.with_context(**self._report_context(
                    options, options['date_from'], date_to))._get_accounts(accounts, 'all')
                # (the Result Brought Forward line has no account: 'rbf')
                compared.append({r.get('id') or 'rbf': r['end_balance'] for r in res})
                continue
            res = report.with_context(**self._report_context(
                options, date_from, date_to))._get_accounts(accounts, 'all')
            compared.append({r.get('id') or 'rbf': r[compared_key] for r in res})
        if compared and not by_period and display in ('movement', 'period_movement'):
            rows = self._with_compared_accounts(options, accounts, rows, compared)
        lines = []
        sides = self._balance_sides(options)
        # the Trial Balance's own columns (the General Ledger maps them)
        totals = [0.0] * (len(compared) + 1 if by_period
                          else (6 if sides else 4) + (len(compared) + 2 if compared else 0))
        for row in rows:
            columns = [row['init_balance'], row['debit'], row['credit'],
                       row['end_balance']]
            if sides:
                columns = self._sides(row['init_balance']) \
                    + [row['debit'], row['credit']] + self._sides(row['end_balance'])
            if by_period:
                columns = [row['init_balance']] + [
                    period.get(row.get('id') or 'rbf', 0.0) for period in compared]
            elif compared:
                previous = [period.get(row.get('id') or 'rbf', 0.0)
                            for period in compared]
                columns += [row['balance']] + previous \
                    + [row['balance'] - previous[0]]
            totals = [t + c for t, c in zip(totals, columns)]
            lines.append({
                'id': 'account_%s' % row['id'] if row.get('id') else 'rbf',
                'name': ' '.join(filter(None, (row['code'], row['name']))),
                'level': 0,
                'columns': columns,
                'unfoldable': bool(row.get('id')),
                # the opening debit / credit (General Ledger account row)
                'init_sides': [row.get('init_debit', 0.0), row.get('init_credit', 0.0)],
            })
        lines.append({'id': 'total', 'name': _("Total"), 'level': 0,
                      'columns': totals, 'class': 'total'})
        return lines

    @staticmethod
    def _ledger_item(account, item):
        """A journal item (or opening line) of the General Ledger
        computation as a report row."""
        return {
            'id': 'aml_%s' % item['lid'] if item.get('lid')
            else 'init_%s' % account.id,
            'name': ' - '.join(str(v) for v in (
                item.get('ldate'), item.get('lcode'),
                item.get('move_name'), item.get('partner_name'),
                item.get('lname')) if v),
            'debit': item['debit'],
            'credit': item['credit'],
            'balance': item['balance'],
            'date': fields.Date.to_date(item.get('ldate')) if item.get('ldate') else False,
        }

    def _ledger_items_many(self, options, line_ids, init_balance=True,
                           sortby='sort_date'):
        """``_ledger_items`` of several unfolded accounts with one General
        Ledger computation: ``{line_id: items}``. The current
        year earnings account keeps its own path (Result Brought Forward
        of all profit and loss accounts)."""
        ids = {line_id: int(line_id.split('_')[1]) for line_id in line_ids
               if line_id.startswith('account_') and line_id.split('_')[1].isdigit()}
        accounts = self.env['account.account'].browse(sorted(set(ids.values()))).exists()
        special = accounts.filtered(lambda a: a.account_type == 'equity_unaffected')
        batch = accounts - special
        by_account = {}
        if batch:
            ledger = self.env[
                'report.base_accounting_kit.report_general_ledger'].with_context(
                **self._report_context(options))
            res = ledger._get_account_move_entry(batch, init_balance, sortby, 'all')
            for account, row in zip(batch, res):
                by_account[account.id] = [self._ledger_item(account, item)
                                          for item in row['move_lines']]
        for account in special:
            by_account[account.id] = self._ledger_items(
                options, 'account_%s' % account.id, init_balance, sortby)
        return {line_id: by_account.get(ids.get(line_id), []) for line_id in line_ids}

    def _ledger_items(self, options, line_id, init_balance=True,
                      sortby='sort_date'):
        """Journal items of an unfolded account, from the General Ledger
        computation (opening line, running balance)."""
        if not line_id.startswith('account_'):
            return []
        account = self.env['account.account'].browse(
            int(line_id.split('_')[1])).exists()
        if not account:
            return []
        ledger = self.env[
            'report.base_accounting_kit.report_general_ledger'].with_context(
            **self._report_context(options))
        res = ledger._get_account_move_entry(account, init_balance, sortby,
                                             'all')
        items = [self._ledger_item(account, item)
                 for item in (res[0]['move_lines'] if res else [])]
        if init_balance and account.account_type == 'equity_unaffected':
            # The Result Brought Forward comes from the earlier years of all
            # profit and loss accounts, not from this account's own lines.
            pl_accounts = self._accounts().filtered(
                lambda a: not a.include_initial_balance)
            _initial, rbf = ledger._get_initial_balances(pl_accounts | account)
            if rbf and rbf['account_id'] == account.id:
                for item in items:
                    item['balance'] += rbf['balance']
                items.insert(0, {'id': 'rbf_%s' % account.id,
                                 'name': _("Result Brought Forward"),
                                 'debit': rbf['debit'],
                                 'credit': rbf['credit'],
                                 'balance': rbf['balance']})
        return items

    def _ledger_args(self, options):
        """``(init_balance, sortby)`` of the unfolded journal items."""
        return True, 'sort_date'

    def _child_lines(self, options, line_id):
        return self._child_lines_many(options, [line_id]).get(line_id, [])

    def _child_lines_many(self, options, line_ids):
        items = self._ledger_items_many(options, line_ids, *self._ledger_args(options))
        return {line_id: self._item_rows(options, line_id, rows)
                for line_id, rows in items.items()}

    def _item_rows(self, options, line_id, items):
        """Rows of the journal items under an unfolded account."""
        if options['columns_by']:
            # journal items: their running balance under their period
            # (opening lines under Initial Balance)
            periods = self._kit_period_columns(self.env.company, options)
            lines = []
            for item in items:
                columns = [''] * (len(periods) + 1)
                index = next((i + 1 for i, (start, stop, _label) in enumerate(periods)
                              if item.get('date') and start <= item['date'] <= stop), 0)
                columns[index] = item['balance']
                lines.append({'id': item['id'], 'name': item['name'], 'level': 1,
                              'parent_id': line_id, 'columns': columns})
            return lines
        if self._balance_sides(options):
            # the running balance under End Debit or End Credit
            blanks = [''] * (len(self._columns(options)) - 6)
            return [{'id': item['id'], 'name': item['name'], 'level': 1,
                     'parent_id': line_id,
                     'columns': ['', '', item['debit'], item['credit']]
                     + self._sides(item['balance']) + blanks}
                    for item in items]
        blanks = [''] * (len(self._columns(options)) - 4)
        return [{'id': item['id'], 'name': item['name'], 'level': 1,
                 'parent_id': line_id,
                 'columns': ['', item['debit'], item['credit'],
                             item['balance']] + blanks}
                for item in items]

    def _line_action(self, options, line_id):
        if line_id.startswith('aml_'):
            line = self.env['account.move.line'].browse(
                int(line_id.split('_')[1])).exists()
            if not line:
                return False
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': line.move_id.id,
                'views': [(False, 'form')],
                'target': 'current',
            }
        if not line_id.startswith('account_'):
            return False
        account = self.env['account.account'].browse(
            int(line_id.split('_')[1])).exists()
        if not account:
            return False
        if self.env.context.get('kit_period_cell'):
            # an amount of a period column: the ledger up to that period's
            # end, so its ending balance is the amount clicked
            return self._kit_ledger_action(options, account, True)
        company = self.env.company
        domain = [
            ('account_id', '=', account.id),
            ('date', '>=', fields.Date.to_string(options['date_from'])),
            ('date', '<=', fields.Date.to_string(options['date_to'])),
            ('company_id', 'in', get_report_branches(company).ids),
            ('parent_state', 'in', ['posted'] if options['target_move'] ==
             'posted' else ['draft', 'posted']),
        ] + self._kit_filter_domain(options)
        action = self.env['ir.actions.act_window']._for_xml_id(
            'account.action_account_moves_all')
        action.update({
            'name': ' '.join(filter(None, (account.code, account.name))),
            'domain': domain,
            'context': {'search_default_posted': 0},
        })
        return action
