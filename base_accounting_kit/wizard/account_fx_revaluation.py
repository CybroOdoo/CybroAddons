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
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import format_date


class AccountFxRevaluation(models.TransientModel):
    """Wizard to revalue open foreign-currency balances at a closing rate and
    book the resulting unrealized gain/loss (with an optional reversal).
    Preview rows before posting, open amounts as of the date, one
    revaluation per date, posted by Chief Accountants."""
    _name = 'account.fx.revaluation'
    _description = 'Foreign Currency Revaluation'

    date = fields.Date(string='Revaluation Date', required=True,
                       default=fields.Date.context_today)
    account_ids = fields.Many2many(
        'account.account', string='Accounts',
        help="Accounts whose open foreign-currency lines are revalued.")
    journal_id = fields.Many2one('account.journal', string='Journal',
                                 required=True)
    gain_account_id = fields.Many2one('account.account',
                                      string='Unrealized Gain Account',
                                      required=True)
    loss_account_id = fields.Many2one('account.account',
                                      string='Unrealized Loss Account',
                                      required=True)
    auto_reverse = fields.Boolean(
        string='Reverse Automatically', default=True,
        help="Post a reversal entry the day after the revaluation date "
             "(unrealized amounts are reversed next period).")
    company_currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    line_ids = fields.One2many(
        'account.fx.revaluation.line', 'wizard_id', string='Preview',
        compute='_compute_line_ids', store=True, readonly=False)
    gain_total = fields.Monetary(compute='_compute_totals', string='Unrealized Gain',
                                 currency_field='company_currency_id')
    loss_total = fields.Monetary(compute='_compute_totals', string='Unrealized Loss',
                                 currency_field='company_currency_id')
    existing_move_id = fields.Many2one(
        'account.move', compute='_compute_existing_move_id',
        string='Already Revalued By')
    can_post = fields.Boolean(compute='_compute_can_post')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env.company
        res.setdefault('journal_id', company.fx_reval_journal_id.id)
        res.setdefault('gain_account_id', company.fx_reval_gain_account_id.id)
        res.setdefault('loss_account_id', company.fx_reval_loss_account_id.id)
        if 'account_ids' in fields_list:
            accounts = self.env['account.account'].search([
                ('company_ids', 'in', company.id),
                ('account_type', 'in', ('asset_receivable', 'liability_payable',
                                        'asset_cash', 'liability_credit_card')),
            ])
            res['account_ids'] = [(6, 0, accounts.ids)]
        return res

    @api.depends('date', 'account_ids')
    def _compute_line_ids(self):
        for wizard in self:
            commands = [fields.Command.clear()]
            if wizard.date:
                for (account, partner, currency), (foreign, booked, revalued) in \
                        wizard._get_open_balances().items():
                    commands.append(fields.Command.create({
                        'account_id': account.id, 'partner_id': partner.id,
                        'currency_id': currency.id, 'amount_currency': foreign,
                        'booked_amount': booked, 'revalued_amount': revalued}))
            wizard.line_ids = commands

    @api.depends('line_ids.adjustment', 'line_ids.include')
    def _compute_totals(self):
        for wizard in self:
            included = wizard.line_ids.filtered('include')
            wizard.gain_total = sum(a for a in included.mapped('adjustment') if a > 0)
            wizard.loss_total = -sum(a for a in included.mapped('adjustment') if a < 0)

    def _existing_domain(self):
        return [('fx_revalued_as_of', '=', self.date), ('state', '=', 'posted'),
                ('company_id', '=', self.env.company.id)]

    @api.depends('date')
    def _compute_existing_move_id(self):
        for wizard in self:
            wizard.existing_move_id = wizard.date and self.env['account.move'].search(
                wizard._existing_domain(), limit=1)

    def _compute_can_post(self):
        self.can_post = self.env.user.has_group('base_accounting_kit.group_account_chief')

    def _open_items_at_date(self, account, base_domain):
        """Open amounts (foreign, company) per item of a reconcilable
        account as of the revaluation date: items still open then, with
        only the matchings up to that date deducted (core partials and
        their ``max_date``), even when paid since."""
        lines = self.env['account.move.line'].search(base_domain + [
            ('account_id', '=', account.id),
            '|', '|', ('reconciled', '=', False),
            ('matched_debit_ids.max_date', '>', self.date),
            ('matched_credit_ids.max_date', '>', self.date)])
        for line in lines:
            foreign, booked = line.amount_currency, line.balance
            for partial in line.matched_debit_ids:  # the item is the credit side
                if partial.max_date <= self.date:
                    foreign += partial.credit_amount_currency
                    booked += partial.amount
            for partial in line.matched_credit_ids:  # the item is the debit side
                if partial.max_date <= self.date:
                    foreign -= partial.debit_amount_currency
                    booked -= partial.amount
            yield line, foreign, booked

    def _get_open_balances(self):
        """Open foreign-currency balances as of the revaluation date.

        - Reconcilable accounts (receivable, payable): the items open at
          the date, from their open amounts at that date.
        - Other accounts (bank, cash ...): the foreign-currency balance
          (core keeps no open amount on non-reconcilable accounts).

        :return: ``{(account, partner, currency): (foreign, booked,
                 revalued)}``, rows with a non-zero adjustment only
        """
        self.ensure_one()
        company = self.env.company
        comp_currency = company.currency_id
        result = {}
        base_domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', company.id),
            ('date', '<=', self.date),
            ('currency_id', '!=', comp_currency.id),
            ('currency_id', '!=', False),
        ]
        AML = self.env['account.move.line']
        # real records also on the unsaved form (onchange gives new ids)
        for account in self.account_ids._origin:
            groups = {}
            if account.reconcile:
                for line, foreign, booked in self._open_items_at_date(account, base_domain):
                    key = (account, line.partner_id, line.currency_id)
                    total = groups.setdefault(key, [0.0, 0.0])
                    total[0] += foreign
                    total[1] += booked
            else:
                for line in AML.search(base_domain + [('account_id', '=', account.id)]):
                    key = (account, self.env['res.partner'], line.currency_id)
                    total = groups.setdefault(key, [0.0, 0.0])
                    total[0] += line.amount_currency
                    total[1] += line.balance
            for key, (foreign, booked) in groups.items():
                if key[2].is_zero(foreign) and comp_currency.is_zero(booked):
                    continue
                revalued = key[2]._convert(foreign, comp_currency, company, self.date)
                if not comp_currency.is_zero(revalued - booked):
                    result[key] = (key[2].round(foreign), comp_currency.round(booked),
                                   comp_currency.round(revalued))
        return result

    def _get_revaluation_lines(self):
        """Unrealized adjustment per account, partner and currency.

        :return: ``{(account, partner, currency): adjustment}``
        """
        return {key: self.env.company.currency_id.round(revalued - booked)
                for key, (_foreign, booked, revalued) in self._get_open_balances().items()}

    def action_revaluate(self):
        self.ensure_one()
        if not self.env.user.has_group('base_accounting_kit.group_account_chief'):
            raise UserError(_("Only Chief Accountants can post a currency revaluation."))
        if self.existing_move_id:
            raise UserError(_(
                "%(date)s is already revalued by %(entry)s. Reset it to draft and "
                "cancel it (with its reversal) to revalue this date again.",
                date=self.date, entry=self.existing_move_id.display_name))
        locks = self.env.company._get_violated_lock_dates(self.date, False, self.journal_id)
        if locks:
            # core would move the entry after the lock, its reversal not
            raise UserError(_(
                "%(date)s is locked (%(locks)s). Revalue on a later date.",
                date=format_date(self.env, self.date),
                locks=self.env['res.company']._format_lock_dates(locks)))
        rows = self.line_ids.filtered(lambda l: l.include and not self.company_currency_id.is_zero(l.adjustment))
        if not rows:
            raise UserError(_(
                "No open foreign-currency balances to revalue on %s.")
                % self.date)
        # As core's exchange difference entries: the line keeps the partner
        # and the foreign currency, with only the company amount changed
        # (amount_currency = 0).
        line_cmds = []
        gains = {}
        for row in rows:
            line_cmds.append((0, 0, {
                'name': _('FX revaluation'),
                'account_id': row.account_id.id,
                'partner_id': row.partner_id.id,
                'currency_id': row.currency_id.id,
                'amount_currency': 0.0,
                'balance': row.adjustment,
            }))
            gains[row.currency_id] = gains.get(row.currency_id, 0.0) + row.adjustment
        for currency, amount in gains.items():
            if self.env.company.currency_id.is_zero(amount):
                continue
            line_cmds.append((0, 0, {
                'name': _('Unrealized FX gain') if amount > 0
                else _('Unrealized FX loss'),
                'account_id': (self.gain_account_id if amount > 0
                               else self.loss_account_id).id,
                'currency_id': currency.id,
                'amount_currency': 0.0,
                'balance': -amount,
            }))
        move = self.env['account.move'].create({
            'journal_id': self.journal_id.id,
            'date': self.date,
            'ref': _('FX revaluation - %s') % self.date,
            'fx_revalued_as_of': self.date,
            'line_ids': line_cmds,
        })
        move.action_post()
        moves = move
        if self.auto_reverse:
            reversal = move._reverse_moves([{
                'date': self.date + relativedelta(days=1),
                'ref': _('Reversal of FX revaluation - %s') % self.date,
            }])
            reversal.action_post()
            moves |= reversal
        return {
            'name': _('FX Revaluation Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            # the journal entries list: company-currency totals, not invoices'
            'views': [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')],
            'domain': [('id', 'in', moves.ids)],
        }


class AccountFxRevaluationLine(models.TransientModel):
    """A preview row of the revaluation: one account, partner and
    currency, with its open amount, booked and revalued amounts."""
    _name = 'account.fx.revaluation.line'
    _description = 'Foreign Currency Revaluation Row'

    wizard_id = fields.Many2one('account.fx.revaluation', required=True, ondelete='cascade')
    include = fields.Boolean(default=True)
    account_id = fields.Many2one('account.account', string='Account', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Partner', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    company_currency_id = fields.Many2one(related='wizard_id.company_currency_id')
    amount_currency = fields.Monetary(string='Open Amount', currency_field='currency_id', readonly=True)
    booked_amount = fields.Monetary(string='Booked', currency_field='company_currency_id', readonly=True)
    revalued_amount = fields.Monetary(string='At Closing Rate', currency_field='company_currency_id',
                                      readonly=True)
    closing_rate = fields.Float(string='Closing Rate', compute='_compute_adjustment', digits=(12, 6))
    adjustment = fields.Monetary(compute='_compute_adjustment', currency_field='company_currency_id')

    @api.depends('booked_amount', 'revalued_amount', 'amount_currency')
    def _compute_adjustment(self):
        for row in self:
            row.adjustment = row.company_currency_id.round(row.revalued_amount - row.booked_amount) \
                if row.company_currency_id else row.revalued_amount - row.booked_amount
            row.closing_rate = row.revalued_amount / row.amount_currency if row.amount_currency else 0.0
