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
import calendar
import html
import logging
import re
from collections import defaultdict
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.fields import Date
from odoo.tools import DEFAULT_SERVER_DATE_FORMAT as DF, float_is_zero
from odoo.exceptions import UserError, ValidationError

from .asset_depreciation_terms import DEPRECIATION_METHODS

_logger = logging.getLogger(__name__)


class AccountAssetAsset(models.Model):
    """
        Model for managing assets with depreciation functionality
    """
    _name = 'account.asset.asset'
    _description = 'Asset/Revenue Recognition'
    _inherit = ['mail.thread', 'asset.depreciation.terms']

    entry_count = fields.Integer(compute='_entry_count',
                                 string='# Asset Entries')
    name = fields.Char(string='Asset Name', required=True)
    code = fields.Char(string='Reference', size=32)
    value = fields.Float(string='Gross Value', required=True,
                         digits=0)
    currency_id = fields.Many2one('res.currency', string='Currency',
                                  required=True,
                                  default=lambda self: self.env.company.currency_id.id)
    company_id = fields.Many2one('res.company', string='Company',
                                 required=True,
                                 default=lambda self: self.env.company)
    note = fields.Text()
    category_id = fields.Many2one('account.asset.category', string='Asset Model',
                                  required=False, change_default=True
                                  )
    date = fields.Date(string='Date', required=True,
                       default=fields.Date.context_today)
    state = fields.Selection(
        [('draft', 'Draft'), ('open', 'Running'), ('paused', 'Paused'),
         ('close', 'Disposed'), ('cancelled', 'Cancelled')],
        'Status', required=True, copy=False, default='draft',
        help="When an asset is created, the status is 'Draft'.\n"
             "If the asset is confirmed, the status goes in 'Running' and the depreciation lines can be posted in the accounting.\n"
             "A running asset can be 'Paused' to temporarily stop its depreciation, then resumed.\n"
             "You can manually close an asset when the depreciation is over. If the last line of depreciation is posted, the asset automatically goes in that status.")
    pause_date = fields.Date(string='Paused On', copy=False, readonly=True)
    active = fields.Boolean(default=True)
    partner_id = fields.Many2one('res.partner', string='Partner')
    method = fields.Selection(
        DEPRECIATION_METHODS,
        string='Computation Method', required=True, default='linear',
        help="Straight line: the value spread evenly over the entries. "
             "Declining: residual value x declining factor. "
             "Declining, then straight line: declining while it gives more "
             "than spreading the residual evenly over the entries left.")
    method_number = fields.Integer(string='Number of Depreciations',
                                   default=5,
                                   help="The number of depreciation's needed to depreciate your asset")
    method_period = fields.Integer(string='Number of Months in a Period',
                                   required=True, default=12,
                                   help="The amount of time between two depreciation's, in months")
    method_end = fields.Date(string='Ending Date')
    method_progress_factor = fields.Float(string='Degressive Factor',
                                          default=0.3,)
    value_residual = fields.Float(compute='_amount_residual',
                                  digits=0, string='Residual Value')
    method_time = fields.Selection(
        [('number', 'Number of Entries'), ('end', 'Ending Date')],
        string='Time Method', required=True,  default='number',
        help="Choose the method to use to compute the dates and number of entries.\n"
             "  * Number of Entries: Fix the number of entries and the time between 2 depreciations.\n"
             "  * Ending Date: Choose the time between 2 depreciations and the date the depreciations won't go beyond.")
    prorata = fields.Boolean(string='Prorata Temporis',
                             help='Indicates that the first depreciation entry for this asset have to be done from the purchase date instead of the first January / Start date of fiscal year')
    depreciation_line_ids = fields.One2many('account.asset.depreciation.line',
                                            'asset_id',
                                            string='Depreciation Lines',
                                            )
    salvage_value = fields.Float(string='Salvage Value', digits=0,

                                 help="It is the amount you plan to have that you cannot depreciate.")
    invoice_id = fields.Many2one('account.move', string='Invoice',
                                 copy=False)
    type = fields.Selection([('sale', 'Sale: Revenue Recognition'),
                             ('purchase', 'Purchase: Asset')], required=True, index=True, default='purchase')


    #asset category
    account_analytic_id = fields.Many2one('account.analytic.account',
                                          string='Analytic Account',
                                          domain="[('company_id', '=', company_id)]")
    account_asset_id = fields.Many2one('account.account',
                                       string='Asset Account', required=True,
                                       domain="[('account_type', '!=', 'asset_receivable'),('account_type', '!=', 'liability_payable'),('account_type', '!=', 'asset_cash'),('account_type', '!=', 'liability_credit_card'),('active', '=', True)]",
                                       help="Account used to record the purchase of the asset at its original price.")
    account_depreciation_id = fields.Many2one(
        'account.account', string='Depreciation Account',
        required=True,
        domain="[('account_type', '!=', 'asset_receivable'),('account_type', '!=', 'liability_payable'),('account_type', '!=', 'asset_cash'),('account_type', '!=', 'liability_credit_card'),('active', '=', True)]",
        help="Account used in the depreciation entries, to decrease the asset value.")
    account_depreciation_expense_id = fields.Many2one(
        'account.account', string='Expense Account',
        required=True,
        domain="[('account_type', '!=', 'asset_receivable'),('account_type', '!=','liability_payable'),('account_type', '!=', 'asset_cash'),('account_type', '!=','liability_credit_card'),('active', '=', True)]",
        help="Account used in the periodical entries, to record a part of the asset as expense.")
    account_disposal_id = fields.Many2one(
        'account.account', string='Gain/Loss Account',
        domain="[('active', '=', True)]",
        help="Account used to book the gain or loss when the asset is sold or "
             "scrapped.")
    journal_id = fields.Many2one('account.journal', string='Journal',
                                 required=True)
    # assets taken over from an earlier system, value changes
    imported_depreciation = fields.Float(
        string="Depreciation Before Import", digits=0, copy=False,
        help="Depreciation already booked before the asset was entered here "
             "(no entry is created for it): only the rest is spread.")
    imported_periods = fields.Integer(
        string="Periods Already Depreciated", copy=False,
        help="Entries already made before the import: the board starts after "
             "them and has that many entries less.")
    acquisition_value = fields.Float(
        string="Acquisition Value", digits=0, readonly=True,
        help="Gross value when the asset was created; later changes are "
             "revaluation and disposal entries (Depreciation Summary).")
    depreciation_removed = fields.Float(
        string="Depreciation Removed", digits=0, copy=False, readonly=True,
        help="Accumulated depreciation taken out by partial disposals.")
    disposal_move_ids = fields.One2many(
        'account.move', 'source_asset_id', string="Value Entries", readonly=True,
        help="Revaluation and disposal entries of the asset.")
    sale_invoice_id = fields.Many2one('account.move', string="Sale Invoice",
                                      copy=False, readonly=True)
    open_asset = fields.Boolean(string='Auto-confirm Assets',
                                help="Check this if you want to automatically confirm the assets of this category when created by invoices.")
    group_entries = fields.Boolean(string='Group Journal Entries',
                                   help="Check this if you want to group the generated entries by categories.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault('acquisition_value', vals.get('value', 0.0))
        return super().create(vals_list)

    def write(self, vals):
        # a draft asset is still being set up: its value is the acquisition
        # (running assets change through revaluation and disposal entries)
        if 'value' in vals:
            for asset in self.filtered(lambda a: a.state == 'draft'):
                super(AccountAssetAsset, asset).write({'acquisition_value': vals['value']})
        return super().write(vals)

    @api.model
    def _init_acquisition_value(self):
        """Upgrade: assets created before keep their value as the
        acquisition value (idempotent)."""
        self.env.cr.execute("""
            UPDATE account_asset_asset SET acquisition_value = value
             WHERE acquisition_value IS NULL OR acquisition_value = 0""")
        return True

    def unlink(self):
        """ Prevents deletion of assets in 'open' or 'close' state or with posted depreciation entries."""
        for asset in self:
            if asset.state in ['open', 'close']:
                raise UserError(
                    _('You cannot delete a document is in %s state.') % (
                        asset.state,))
            for depreciation_line in asset.depreciation_line_ids:
                if depreciation_line.move_id:
                    raise UserError(_(
                        'You cannot delete a document that contains posted entries.'))
        return super().unlink()

    def _get_last_depreciation_date(self):
        """
        @param id: ids of a account.asset.asset objects
        @return: Returns a dictionary of the effective dates of the last depreciation entry made for given asset ids. If there isn't any, return the purchase date of this asset
        """
        self.env.cr.execute("""
            SELECT a.id as id, COALESCE(MAX(m.date),a.date) AS date
            FROM account_asset_asset a
            LEFT JOIN account_asset_depreciation_line rel ON (rel.asset_id = a.id)
            LEFT JOIN account_move m ON (rel.move_id = m.id)
            WHERE a.id IN %s
            GROUP BY a.id, m.date """, (tuple(self.ids),))
        result = dict(self.env.cr.fetchall())
        return result

    @api.onchange('category_id')
    def gross_value(self):
        """Update the 'value' field based on the 'price' of the selected 'category_id'."""
        self.value = self.category_id.price
    @api.onchange('method')
    def onchange_method(self):
        if self.depreciation_line_ids:
            self.depreciation_line_ids = [(fields.Command.clear())]


    @api.model
    def _cron_generate_entries(self):
        """Scheduled action: post the depreciation entries of running assets
        that are due as of today."""
        self.compute_generated_entries(fields.Date.today())

    @api.model
    def compute_generated_entries(self, date, asset_type=None):
        """Compute generated entries for assets based on the provided date and asset type."""
        # Entries generated : one by grouped category and one by asset from ungrouped category
        created_move_ids = []
        type_domain = []
        if asset_type:
            type_domain = [('type', '=', asset_type)]

        ungrouped_assets = self.env['account.asset.asset'].search(
            type_domain + [('state', '=', 'open'),
                           ('category_id.group_entries', '=', False)])
        created_move_ids += ungrouped_assets._compute_entries(date,
                                                              group_entries=False)

        for grouped_category in self.env['account.asset.category'].search(
                type_domain + [('group_entries', '=', True)]):
            assets = self.env['account.asset.asset'].search(
                [('state', '=', 'open'),
                 ('category_id', '=', grouped_category.id)])
            created_move_ids += assets._compute_entries(date,
                                                        group_entries=True)
        return created_move_ids

    def _compute_board_amount(self, sequence, residual_amount, amount_to_depr,
                              undone_dotation_number,
                              posted_depreciation_line_ids, total_days,
                              depreciation_date):
        """Compute the depreciation amount for a specific sequence in the asset's depreciation schedule."""
        amount = 0
        if sequence == undone_dotation_number:
            amount = residual_amount
        else:
            if self.method == 'linear':
                amount = amount_to_depr / (undone_dotation_number - len(
                    posted_depreciation_line_ids))
                if self.prorata:
                    amount = amount_to_depr / self.method_number
                    if sequence == 1:
                        if self.method_period % 12 != 0:
                            date = datetime.strptime(str(self.date),
                                                     '%Y-%m-%d')
                            month_days = \
                                calendar.monthrange(date.year, date.month)[1]
                            days = month_days - date.day + 1
                            amount = (
                                             amount_to_depr / self.method_number) / month_days * days
                        else:
                            days = (self.company_id.compute_fiscalyear_dates(
                                depreciation_date)[
                                        'date_to'] - depreciation_date).days + 1
                            amount = (
                                             amount_to_depr / self.method_number) / total_days * days
            elif self.method == 'degressive':
                amount = residual_amount * self.method_progress_factor
                if self.prorata:
                    if sequence == 1:
                        if self.method_period % 12 != 0:
                            date = datetime.strptime(str(self.date),
                                                     '%Y-%m-%d')
                            month_days = \
                                calendar.monthrange(date.year, date.month)[1]
                            days = month_days - date.day + 1
                            amount = (
                                             residual_amount * self.method_progress_factor) / month_days * days
                        else:
                            days = (self.company_id.compute_fiscalyear_dates(
                                depreciation_date)[
                                        'date_to'] - depreciation_date).days + 1
                            amount = (
                                             residual_amount * self.method_progress_factor) / total_days * days
            elif self.method == 'declining_to_linear':
                # declining while it beats spreading the residual evenly
                # over the entries left, then straight line
                left = undone_dotation_number - sequence + 1
                amount = max(residual_amount * self.method_progress_factor,
                             residual_amount / left if left > 0 else residual_amount)
                if self.prorata and sequence == 1:
                    amount *= self._first_period_share(depreciation_date, total_days)
        return amount

    def _first_period_share(self, depreciation_date, total_days):
        """Share of the first period used pro rata from the acquisition
        date (as the straight line and declining methods count it)."""
        if self.method_period % 12 != 0:
            month_days = calendar.monthrange(self.date.year, self.date.month)[1]
            return (month_days - self.date.day + 1) / month_days
        days = (self.company_id.compute_fiscalyear_dates(depreciation_date)['date_to']
                - depreciation_date).days + 1
        return days / total_days

    def _compute_board_undone_dotation_nb(self, depreciation_date, total_days):
        """Compute the number of remaining depreciations for an asset based on the depreciation date and total days."""
        undone_dotation_number = max(self.method_number - self.imported_periods, 1)
        if self.method_time == 'end':
            end_date = datetime.strptime(str(self.method_end), DF).date()
            undone_dotation_number = 0
            while depreciation_date <= end_date:
                depreciation_date = date(depreciation_date.year,
                                         depreciation_date.month,
                                         depreciation_date.day) + relativedelta(
                    months=+self.method_period)
                undone_dotation_number += 1
        if self.prorata:
            undone_dotation_number += 1
        return undone_dotation_number

    def compute_depreciation_board(self):
        """
            Compute the depreciation schedule for the asset based on its current state and parameters.
            This method calculates the depreciation amount for each period and generates depreciation entries accordingly.
        """
        self.ensure_one()
        posted_depreciation_line_ids = self.depreciation_line_ids.filtered(
            lambda x: x.move_check).sorted(key=lambda l: l.depreciation_date)
        unposted_depreciation_line_ids = self.depreciation_line_ids.filtered(
            lambda x: not x.move_check)

        # Remove old unposted depreciation lines. We cannot use unlink() with One2many field
        commands = [(2, line_id.id, False) for line_id in
                    unposted_depreciation_line_ids]

        # Spread what no entry covers yet (a line linked to a draft entry
        # keeps its amount).
        to_spread = self.value - self.salvage_value - self.imported_depreciation \
            + self.depreciation_removed - sum(posted_depreciation_line_ids.mapped('amount'))
        if not self.currency_id.is_zero(to_spread):
            amount_to_depr = residual_amount = to_spread
            if self.prorata:
                # if we already have some previous validated entries, starting date is last entry + method perio
                if posted_depreciation_line_ids and \
                        posted_depreciation_line_ids[-1].depreciation_date:
                    last_depreciation_date = \
                        posted_depreciation_line_ids[-1].depreciation_date
                    depreciation_date = last_depreciation_date + relativedelta(
                        months=+self.method_period)
                else:
                    depreciation_date = datetime.strptime(
                        str(self._get_last_depreciation_date()[self.id]),
                        DF).date()
            else:
                # depreciation_date = 1st of January of purchase year if annual valuation, 1st of
                # purchase month in other cases
                if self.method_period >= 12:
                    if self.company_id.fiscalyear_last_month:
                        asset_date = date(year=int(self.date.year),
                                          month=int(
                                              self.company_id.fiscalyear_last_month),
                                          day=int(
                                              self.company_id.fiscalyear_last_day)) + relativedelta(
                            days=1) + \
                                     relativedelta(year=int(
                                         self.date.year))  # e.g. 2018-12-31 +1 -> 2019
                    else:
                        asset_date = datetime.strptime(
                            str(self.date)[:4] + '-01-01', DF).date()
                else:
                    asset_date = datetime.strptime(str(self.date)[:7] + '-01',
                                                   DF).date()
                # if we already have some previous validated entries, starting date isn't 1st January but last entry + method period
                if posted_depreciation_line_ids and \
                        posted_depreciation_line_ids[-1].depreciation_date:
                    last_depreciation_date = datetime.strptime(str(
                        posted_depreciation_line_ids[-1].depreciation_date),
                        DF).date()
                    depreciation_date = last_depreciation_date + relativedelta(
                        months=+self.method_period)
                else:
                    depreciation_date = asset_date
                    if self.start_next_period:
                        # nothing for the period of the acquisition
                        depreciation_date += relativedelta(months=self.method_period)
                    # imported asset: after the periods already depreciated
                    depreciation_date += relativedelta(
                        months=self.method_period * self.imported_periods)
            day = depreciation_date.day
            month = depreciation_date.month
            year = depreciation_date.year
            total_days = 366 if calendar.isleap(year) else 365

            undone_dotation_number = self._compute_board_undone_dotation_nb(
                depreciation_date, total_days)

            for x in range(len(posted_depreciation_line_ids),
                           undone_dotation_number):
                sequence = x + 1
                amount = self._compute_board_amount(sequence, residual_amount,
                                                    amount_to_depr,
                                                    undone_dotation_number,
                                                    posted_depreciation_line_ids,
                                                    total_days,
                                                    depreciation_date)

                amount = self.currency_id.round(amount)
                if float_is_zero(amount,
                                 precision_rounding=self.currency_id.rounding):
                    continue
                residual_amount -= amount
                vals = {
                    'amount': amount,
                    'asset_id': self.id,
                    'sequence': sequence,
                    'name': (self.code or '') + '/' + str(sequence),
                    'remaining_value': residual_amount if residual_amount >= 0 else 0.0,
                    'depreciated_value': self.value + self.depreciation_removed - (
                            self.salvage_value + residual_amount),
                    'depreciation_date': depreciation_date.strftime(DF),
                }
                commands.append((0, False, vals))
                # Considering Depr. Period as months
                depreciation_date = date(year, month, day) + relativedelta(
                    months=+self.method_period)
                day = depreciation_date.day
                month = depreciation_date.month
                year = depreciation_date.year

        # Only the schedule: each entry is created and posted when its line
        # comes due (validate, the daily cron or the Generate Entries wizard).
        self.write({'depreciation_line_ids': commands})
        return True

    def validate(self):
        """Run the asset: build its board if needed, then create and post
        the entries already due. Later entries are created by the daily
        cron when their date comes."""
        self.write({'state': 'open'})
        today = fields.Date.context_today(self)
        for asset in self:
            if not asset.depreciation_line_ids:
                asset.compute_depreciation_board()
            asset.message_post(body=_('Asset created'))
            asset._compute_entries(
                today, group_entries=asset.category_id.group_entries)
        return True


    def pause(self):
        """Temporarily stop the depreciation of a running asset: the cron
        only creates entries for running assets."""
        for asset in self:
            if asset.state == 'open':
                asset.write({'state': 'paused',
                             'pause_date': fields.Date.context_today(asset)})
                asset.message_post(body=_("Asset depreciation paused."))
        return True

    def resume(self):
        """Resume a paused asset: move the remaining board lines forward by
        the paused duration."""
        today = fields.Date.context_today(self)
        for asset in self:
            if asset.state != 'paused':
                continue
            gap = (today - asset.pause_date).days if asset.pause_date else 0
            if gap > 0:
                for line in asset.depreciation_line_ids.filtered(
                        lambda l: not l.move_check and l.depreciation_date):
                    line.depreciation_date += relativedelta(days=gap)
            asset.write({'state': 'open', 'pause_date': False})
            asset.message_post(body=_("Asset depreciation resumed."))
        return True

    def _get_accumulated_depreciation(self):
        """Depreciation booked on the asset: posted entries, the depreciation
        before import, less what partial disposals took out."""
        self.ensure_one()
        return sum(self.depreciation_line_ids.filtered(
            lambda l: l.move_posted_check).mapped('amount')) \
            + self.imported_depreciation - self.depreciation_removed

    def set_to_close(self):
        """Open the sell/dispose wizard for this asset."""
        self.ensure_one()
        return {
            'name': _('Sell or Dispose'),
            'type': 'ir.actions.act_window',
            'res_model': 'asset.dispose',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_asset_id': self.id, 'active_id': self.id,
                        'active_model': 'account.asset.asset'},
        }

    def action_revaluate(self):
        """Open the revaluation wizard for this asset."""
        self.ensure_one()
        return {
            'name': _('Modify Value'),
            'type': 'ir.actions.act_window',
            'res_model': 'asset.revaluation',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_asset_id': self.id, 'active_id': self.id,
                        'active_model': 'account.asset.asset'},
        }

    def _dispose(self, disposal_date, sale_value=0.0, sale_account=None, percent=100.0,
                 sale_invoice=None):
        """Post the disposal journal entry (remove the gross value, reverse
        the accumulated depreciation, book proceeds and the gain/loss).
        All of it: the asset is closed. A share (``percent`` < 100): that
        share of the value and depreciation goes, the rest keeps
        depreciating. Proceeds booked on the account the sale
        invoice credited clear it."""
        self.ensure_one()
        if not self.account_disposal_id:
            raise UserError(_(
                "Set a Gain/Loss account on the asset (or its category) "
                "before disposing of it."))
        if not 0 < percent <= 100:
            raise UserError(_("The share disposed is between 0 and 100%."))
        self._check_asset_date(disposal_date)
        full = self.currency_id.compare_amounts(percent, 100.0) == 0
        # Post the depreciation due up to the disposal date; a full disposal
        # drops the rest of the board.
        if self.state == 'open':
            self._compute_entries(
                disposal_date,
                group_entries=self.category_id.group_entries)
        if full:
            unposted = self.depreciation_line_ids.filtered(lambda l: not l.move_check)
            if unposted:
                self.write({'depreciation_line_ids': [(2, l.id, False)
                                                      for l in unposted]})
        share = percent / 100.0
        gross_value = self.currency_id.round(self.value * share)
        accumulated = self.currency_id.round(self._get_accumulated_depreciation() * share)
        partner_id = self.partner_id.id
        lines = []
        if accumulated:
            lines.append((0, 0, {
                'name': _('Accumulated depreciation'),
                'account_id': self.account_depreciation_id.id,
                'debit': accumulated, 'credit': 0.0, 'partner_id': partner_id}))
        lines.append((0, 0, {
            'name': _('Asset disposal'),
            'account_id': self.account_asset_id.id,
            'debit': 0.0, 'credit': gross_value, 'partner_id': partner_id}))
        if sale_value and sale_account:
            lines.append((0, 0, {
                'name': _('Disposal proceeds'),
                'account_id': sale_account.id,
                'debit': sale_value, 'credit': 0.0, 'partner_id': partner_id}))
        # proceeds - net book value: >0 gain, <0 loss
        diff = sale_value + accumulated - gross_value
        if self.currency_id.compare_amounts(diff, 0.0) > 0:
            lines.append((0, 0, {
                'name': _('Gain on disposal'),
                'account_id': self.account_disposal_id.id,
                'debit': 0.0, 'credit': diff, 'partner_id': partner_id}))
        elif self.currency_id.compare_amounts(diff, 0.0) < 0:
            lines.append((0, 0, {
                'name': _('Loss on disposal'),
                'account_id': self.account_disposal_id.id,
                'debit': -diff, 'credit': 0.0, 'partner_id': partner_id}))
        move = self.env['account.move'].create({
            'ref': _('Disposal of %s') % (self.code or self.name) if full else
            _('Disposal of %(share)s%% of %(asset)s', share=round(percent, 2),
              asset=self.code or self.name),
            'date': disposal_date,
            'journal_id': self.journal_id.id,
            'line_ids': lines,
            'source_asset_id': self.id,
        })
        move.action_post()
        if sale_invoice:
            self.sale_invoice_id = sale_invoice
        if full:
            self.write({'state': 'close'})
            self.message_post(
                body=_("Asset disposed. Disposal entry %s posted.") % move.name)
        else:
            self.write({
                'value': self.value - gross_value,
                'salvage_value': self.currency_id.round(self.salvage_value * (1 - share)),
                'depreciation_removed': self.depreciation_removed + accumulated,
            })
            self.compute_depreciation_board()
            self.message_post(body=_(
                "%(share)s%% of the asset disposed. Disposal entry %(move)s posted.",
                share=round(percent, 2), move=move.name))
        return move

    @api.model
    def _link_old_value_entries(self):
        """Upgrade: disposal and revaluation entries booked before they
        were linked to their asset (``source_asset_id``) are linked
        now, so Depreciation Summary sees them. Those entries carry the
        reference "Disposal of X" / "Revaluation of X", X being the asset's
        code or name. An entry is linked only when X names exactly one
        asset of its company and the entry has a line on that asset's
        account; anything else is left alone and logged. Linked entries are
        not searched again, so running it twice does nothing.

        :return: number of entries linked
        """
        Move = self.env['account.move']
        assets = self.with_context(active_test=False).search([])
        linked = 0
        for company in assets.company_id:
            company_assets = assets.filtered(lambda a: a.company_id == company)
            by_reference = defaultdict(list)
            for asset in company_assets:
                by_reference[asset.code or asset.name].append(asset)
            # the reference was written in the user's language: English and
            # the company's language cover what the old code produced
            templates = set()
            for lang in {'en_US', company.partner_id.lang or 'en_US'}:
                translate = self.with_context(lang=lang).env._
                templates.update((translate('Disposal of %s'), translate('Revaluation of %s')))
            affixes = [template.partition('%s')[::2] for template in templates]
            like = lambda text: re.sub(r'([%_\\])', r'\\\1', text)
            ref_domain = []
            for head, tail in affixes:
                leaf = [('ref', '=like', like(head) + '%' + like(tail))]
                ref_domain = ['|'] + ref_domain + leaf if ref_domain else leaf
            moves = Move.search([
                ('company_id', '=', company.id), ('state', '=', 'posted'),
                ('source_asset_id', '=', False)] + ref_domain)
            for move in moves:
                candidates = set()
                for head, tail in affixes:
                    if move.ref.startswith(head) and move.ref.endswith(tail):
                        reference = move.ref[len(head):len(move.ref) - len(tail)]
                        candidates.update(by_reference.get(reference, []))
                asset = candidates.pop() if len(candidates) == 1 else None
                if asset and asset.account_asset_id in move.line_ids.account_id:
                    move.source_asset_id = asset
                    linked += 1
                else:
                    _logger.info("Entry %s (%s) not linked to an asset: %s",
                                 move.name, move.ref,
                                 "no line on the asset account" if asset
                                 else "no single asset with that reference")
        if linked:
            _logger.info("%s disposal / revaluation entries linked to their asset.", linked)
        return linked

    def _revaluate(self, amount, date, account):
        """Change the asset's gross value by ``amount`` (positive: increase,
        Dr asset / Cr the chosen account; negative: decrease, Dr the
        chosen account / Cr asset), post the entry and re-spread the
        remaining depreciation."""
        self.ensure_one()
        if self.state not in ('open', 'paused'):
            raise UserError(_("Only a running asset can be revaluated."))
        if self.currency_id.is_zero(amount):
            raise UserError(_("Enter the amount of the change."))
        if amount < 0 and self.currency_id.compare_amounts(-amount, self.value_residual) > 0:
            raise UserError(_("The decrease is more than the value still to depreciate (%s).",
                              self.value_residual))
        self._check_asset_date(date)
        debit, credit = (self.account_asset_id, account) if amount > 0 else (account, self.account_asset_id)
        move = self.env['account.move'].create({
            'ref': _('Revaluation of %s') % (self.code or self.name),
            'date': date,
            'journal_id': self.journal_id.id,
            'source_asset_id': self.id,
            'line_ids': [
                (0, 0, {'name': _('Asset revaluation'),
                        'account_id': debit.id,
                        'debit': abs(amount), 'credit': 0.0,
                        'partner_id': self.partner_id.id}),
                (0, 0, {'name': _('Asset revaluation'),
                        'account_id': credit.id,
                        'debit': 0.0, 'credit': abs(amount),
                        'partner_id': self.partner_id.id}),
            ],
        })
        move.action_post()
        self.value += amount
        self.compute_depreciation_board()
        self.message_post(body=_(
            "Asset value increased by %s. Revaluation entry %s posted.") % (amount, move.name)
            if amount > 0 else _("Asset value decreased by %s. Revaluation entry %s posted.") % (
            -amount, move.name))
        return move

    def _check_asset_date(self, day):
        """Entries of the asset cannot go into a locked period."""
        self.ensure_one()
        lock = self.company_id._get_user_fiscal_lock_date(self.journal_id)
        if lock and day <= lock:
            raise UserError(_("%(date)s is in a locked period (until %(lock)s): choose a later date.",
                              date=day, lock=lock))

    @api.model
    def _kit_fix_posted_messages(self):
        """Rebuild the asset messages posted as escaped HTML by earlier versions
        ("Depreciation line posted" shown as ``<span>...</span><div>...``):
        description and values are read from the old text and written back
        with ``Markup``, values escaped. Returns the number of messages."""
        messages = self.env['mail.message'].sudo().search([
            ('model', '=', self._name),
            ('body', 'like', '&lt;span&gt;%&lt;/span&gt;'),
        ])
        fixed = 0
        for message in messages:
            text = html.unescape(re.sub(r'</?p>', '', str(message.body)))
            head = re.match(r'\s*<span>(.*?)</span>', text, re.S)
            if not head:
                continue
            body = Markup('<span>%s</span>') % html.unescape(head.group(1))
            for name, value in re.findall(
                    r'<div>.*?<b>(.*?)</b>:\s*(.*?)</div>', text, re.S):
                body += Markup(
                    '<div> &nbsp; &nbsp; &bull; <b>%s</b>: %s</div>') % (
                    html.unescape(name), html.unescape(value))
            message.body = body
            fixed += 1
        return fixed

    def set_to_draft(self):
        """Set the asset's state to 'draft'."""
        self.write({'state': 'draft'})

    @api.depends('value', 'salvage_value', 'imported_depreciation', 'depreciation_removed',
                 'depreciation_line_ids.move_posted_check',
                 'depreciation_line_ids.amount')
    def _amount_residual(self):
        """Residual value: gross value minus the posted depreciation and the
        salvage value."""
        for record in self:
            total_amount = 0.0
            for line in record.depreciation_line_ids:
                if line.move_posted_check:
                    total_amount += line.amount
            record.value_residual = record.value - total_amount - record.salvage_value \
                - record.imported_depreciation + record.depreciation_removed

    @api.onchange('company_id')
    def onchange_company_id(self):
        """Update the 'currency_id' field based on the selected 'company_id'."""
        self.currency_id = self.company_id.currency_id.id

    @api.depends('depreciation_line_ids.move_id')
    def _entry_count(self):
        """Compute the number of entries related to the asset based on the depreciation lines."""
        for asset in self:
            # A not-yet-saved asset has a NewId (not an int), which is not a
            # valid domain value; it trivially has no posted entries yet.
            if not isinstance(asset.id, int):
                asset.entry_count = 0
                continue
            res = self.env['account.asset.depreciation.line'].search_count(
                [('asset_id', '=', asset.id), ('move_id', '!=', False)])
            asset.entry_count = res or 0

    @api.constrains('prorata', 'method_time')
    def _check_prorata(self):
        """Check if prorata temporis can be applied for the given asset based on the 'prorata' and 'method_time' fields."""
        if self.prorata and self.method_time != 'number':
            raise ValidationError(_(
                'Prorata temporis can be applied only for time method "number of depreciations".'))

    @api.onchange('category_id')
    def onchange_category_id(self):
        """Update the fields of the asset based on the selected 'category_id'."""
        vals = self.onchange_category_id_values(self.category_id.id)
        # We cannot use 'write' on an object that doesn't exist yet
        if vals:
            for k, v in vals['value'].items():
                setattr(self, k, v)

    def onchange_category_id_values(self, category_id):
        """Update the fields of the asset based on the selected 'category_id'."""
        if category_id:
            category = self.env['account.asset.category'].browse(category_id)
            return {
                'value': {
                    'method': category.method,
                    'method_number': category.method_number,
                    'method_time': category.method_time,
                    'method_period': category.method_period,
                    'method_progress_factor': category.method_progress_factor,
                    'method_end': category.method_end,
                    'prorata': category.prorata,
                    'start_next_period': category.start_next_period,
                    'annual_rate': category.annual_rate,
                    'journal_id':category.journal_id.id,
                    'account_asset_id':category.account_asset_id.id,
                    'account_depreciation_id':category.account_depreciation_id.id,
                    'account_depreciation_expense_id':category.account_depreciation_expense_id.id,
                    'account_disposal_id': category.account_disposal_id.id,
                    'account_analytic_id':category.account_analytic_id.id
                }
            }

    @api.onchange('method_time')
    def onchange_method_time(self):
        """Update the 'prorata' field based on the selected 'method_time' value."""
        if self.method_time != 'number':
            self.prorata = False

    def copy_data(self, default=None):
        """Copies the data of the current record with the option to override
        default values (batch-safe: Odoo 19 ``copy_data`` returns a list)."""
        default = dict(default or {})
        vals_list = super().copy_data(default=default)
        for asset, vals in zip(self, vals_list):
            vals['name'] = asset.name + _(' (copy)')
        return vals_list

    def _compute_entries(self, date, group_entries=False):
        """Compute depreciation entries for the given date."""
        depreciation_ids = self.env['account.asset.depreciation.line'].search([
            ('asset_id', 'in', self.ids), ('depreciation_date', '<=', date),
            ('move_check', '=', False)])
        if group_entries:
            return depreciation_ids.with_context(
                depreciation_date=date).create_grouped_move()
        return depreciation_ids.create_move()

    value_entry_count = fields.Integer(compute='_compute_value_entry_count')

    @api.depends('disposal_move_ids')
    def _compute_value_entry_count(self):
        for asset in self:
            asset.value_entry_count = len(asset.disposal_move_ids)

    def _open_moves(self, moves, name):
        """The moves in a form (one) or a list (several)."""
        if len(moves) == 1:
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'name': name,
                    'res_id': moves.id, 'views': [(False, 'form')]}
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'name': name,
                'domain': [('id', 'in', moves.ids)],
                'views': [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')]}

    def action_open_bill(self):
        """The vendor bill the asset comes from."""
        self.ensure_one()
        return self._open_moves(self.invoice_id, _("Vendor Bill"))

    def action_open_value_entries(self):
        """Revaluation and disposal entries of the asset."""
        self.ensure_one()
        return self._open_moves(self.disposal_move_ids, _("Value Entries"))

    def action_open_sale_invoice(self):
        """The invoice the asset was sold with."""
        self.ensure_one()
        return self._open_moves(self.sale_invoice_id, _("Sale Invoice"))

    def open_entries(self):
        """Return a dictionary to open journal entries related to the asset."""
        move_ids = []
        for asset in self:
            for depreciation_line in asset.depreciation_line_ids:
                if depreciation_line.move_id:
                    move_ids.append(depreciation_line.move_id.id)
        return {
            'name': _('Journal Entries'),
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'views': [(self.env.ref('account.view_move_tree').id, 'list'), (False, 'form')],
            'view_id': False,
            'type': 'ir.actions.act_window',
            'domain': [('id', 'in', move_ids)],
        }

    def action_save_model(self):
        return{
            'type': 'ir.actions.act_window',
            'name': _('Asset Model'),
            'res_model': 'account.asset.category',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_price': self.value,
                        'default_method_time':self.method_time,
                        'default_method_end':self.method_end,
                        'default_method_number':self.method_number,
                        'default_method_period':self.method_period,
                        'default_method':self.method,
                        'default_company_id':self.company_id.id,
                        'default_method_progress_factor':self.method_progress_factor,
                        'default_prorata':self.prorata,
                        'default_start_next_period': self.start_next_period,
                        'default_annual_rate': self.annual_rate,
                        'default_group_entries':self.group_entries,
                        'default_open_asset':self.open_asset,
                        'default_account_analytic_id':self.account_analytic_id.id,
                        'default_account_depreciation_expense_id':self.account_depreciation_expense_id.id,
                        'default_account_depreciation_id':self.account_depreciation_id.id,
                        'default_account_asset_id':self.account_asset_id.id,
                        'default_journal_id':self.journal_id.id,
                        'default_asset_id': self.id,
                        }
        }

    def action_cancel_assets(self):
        """Cancel the asset: reverse posted depreciation entries (never delete
        posted accounting moves) and drop the remaining draft entries/lines."""
        today = fields.Date.context_today(self)
        for asset in self:
            moves = asset.depreciation_line_ids.mapped('move_id')
            posted_moves = moves.filtered(lambda m: m.state == 'posted')
            draft_moves = moves.filtered(lambda m: m.state == 'draft')
            if posted_moves:
                posted_moves._reverse_moves([
                    {'ref': _('Reversal of asset %s', asset.name),
                     'date': today}
                    for _move in posted_moves], cancel=True)
            draft_moves.unlink()
            asset.depreciation_line_ids.unlink()
            asset.state = 'cancelled'
