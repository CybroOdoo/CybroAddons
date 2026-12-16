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
from odoo import _, models


class DynamicGeneralLedger(models.AbstractModel):
    """General Ledger: the account rows of the dynamic Trial Balance
    (``_get_accounts``) shown as Debit / Credit / Balance, and the journal
    items of an account (``_get_account_move_entry``) loaded when it is
    unfolded. No computation of its own."""
    _name = 'account.dynamic.report.general_ledger'
    _inherit = 'account.dynamic.report.trial_balance'
    _description = 'General Ledger'

    _filters = ('date', 'comparison', 'target_move', 'journals', 'partners',
                'analytic', 'accounts')
    _columns_by = False

    def _report_title(self):
        return _("General Ledger")

    def _option_defs(self):
        # one Balance column: the debit / credit balances are the Trial
        # Balance's layout
        return [definition for definition in super()._option_defs()
                if definition['key'] != 'balance_side'] + [
            {'key': 'initial_balance', 'label': _("Include Initial Balances"),
             'type': 'bool', 'default': True},
            {'key': 'sortby', 'label': _("Sort by"), 'type': 'select',
             'default': 'sort_date',
             'values': {'sort_date': _("Date"),
                        'sort_journal_partner': _("Journal & Partner")}}]

    def _columns(self, options):
        periods = self._comparison_periods(self.env.company, options)
        return [{'name': _("Debit"), 'type': 'monetary'},
                {'name': _("Credit"), 'type': 'monetary'},
                {'name': _("Balance"), 'type': 'monetary'}] + [
            {'name': label, 'type': 'monetary'}
            for _from, _to, label in periods]

    def _display_account(self, options):
        """Without the initial balances there is no opening column: "With
        movements" then means movements of the period only."""
        display = super()._display_account(options)
        if display == 'movement' and not options['initial_balance']:
            return 'period_movement'
        return display

    def _compared_amount_key(self, options):
        """With the initial balances, Balance is the balance at the end of
        the period: the earlier periods show theirs too, not their
        movement."""
        return 'end_balance' if options['initial_balance'] else 'balance'

    def _lines(self, options):
        n_periods = options['comparison']['periods']
        lines = super()._lines(options)
        totals = [0.0, 0.0]
        for line in lines:
            col = line['columns']
            debit, credit = col[1], col[2]
            if options['initial_balance']:
                # the row is the sum of its lines: opening line + items
                opening = line.pop('init_sides', [0.0, 0.0])
                debit, credit = debit + opening[0], credit + opening[1]
                if line.get('class') == 'total':
                    debit, credit = totals
                else:
                    totals = [totals[0] + debit, totals[1] + credit]
            line.pop('init_sides', None)
            balance = col[3] if options['initial_balance'] \
                else col[1] - col[2]
            line['columns'] = [debit, credit, balance] + (
                col[5:5 + n_periods] if n_periods else [])
        return lines

    def _ledger_args(self, options):
        return options['initial_balance'], options['sortby']

    def _item_rows(self, options, line_id, items):
        blanks = [''] * options['comparison']['periods']
        return [{'id': item['id'], 'name': item['name'], 'level': 1,
                 'parent_id': line_id,
                 'columns': [item['debit'], item['credit'],
                             item['balance']] + blanks}
                for item in items]
