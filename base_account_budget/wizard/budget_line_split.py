# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Split budget lines into months or quarters."""
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class BudgetLineSplit(models.TransientModel):
    """Cut the chosen lines of a draft budget into one line per month or
    quarter; the planned amount is shared out by days."""
    _name = 'budget.line.split'
    _description = 'Spread Budget Lines by Period'

    budget_id = fields.Many2one('budget.budget', string="Budget", required=True,
                                readonly=True)
    split_line_ids = fields.Many2many(
        'budget.lines', string="Lines", required=True,
        domain="[('budget_id', '=', budget_id), ('phasing_method', '=', 'even')]")
    period_size = fields.Selection(
        selection=[('month', 'Months'), ('quarter', 'Quarters')],
        string="Split Into", required=True, default='month')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        budget = self.env['budget.budget'].browse(
            self.env.context.get('default_budget_id')
            or self.env.context.get('active_id')).exists()
        if budget:
            values['budget_id'] = budget.id
            values['split_line_ids'] = [fields.Command.set(
                budget.budget_line.filtered(lambda l: l.phasing_method == 'even').ids)]
        return values

    def _split_ranges(self, start, end):
        """Consecutive (start, end) pieces of ``start``..``end`` cut at the
        month or quarter boundaries (calendar quarters)."""
        step = 3 if self.period_size == 'quarter' else 1
        ranges = []
        cursor = start
        while cursor <= end:
            first_month = cursor.month - (cursor.month - 1) % step
            boundary = cursor.replace(month=first_month, day=1) + relativedelta(months=step)
            piece_end = min(end, boundary - timedelta(days=1))
            ranges.append((cursor, piece_end))
            cursor = piece_end + timedelta(days=1)
        return ranges

    def action_cut_lines(self):
        self.ensure_one()
        if self.budget_id.state != 'draft':
            raise UserError(_("Only the lines of a draft budget can be spread by period."))
        dated = self.split_line_ids.filtered(lambda l: l.phasing_method != 'even')
        if dated:
            raise UserError(_("Lines due at a date cannot be spread by period: %s",
                              ', '.join(dated.mapped('general_budget_id.name'))))
        new_lines = self.env['budget.lines']
        for line in self.split_line_ids:
            pieces = self._split_ranges(line.date_from, line.date_to)
            if len(pieces) < 2:
                continue
            total_days = (line.date_to - line.date_from).days + 1
            currency = line.currency_id
            left = line.planned_amount
            values = []
            for index, (start, end) in enumerate(pieces):
                if index == len(pieces) - 1:
                    amount = left
                else:
                    amount = currency.round(line.planned_amount * ((end - start).days + 1) / total_days)
                    left -= amount
                values.append({
                    'budget_id': line.budget_id.id,
                    'general_budget_id': line.general_budget_id.id,
                    'analytic_account_id': line.analytic_account_id.id,
                    'date_from': start, 'date_to': end,
                    'planned_amount': currency.round(amount),
                    'phasing_method': 'even',
                })
            new_lines |= self.env['budget.lines'].create(values)
            line.unlink()
        if new_lines:
            self.budget_id.message_post(body=_("Lines spread by %(size)s: %(count)s lines.",
                                               size=dict(self._fields['period_size']._description_selection(
                                                   self.env))[self.period_size].lower(),
                                               count=len(new_lines)))
        return {'type': 'ir.actions.act_window_close'}
