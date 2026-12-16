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
"""Copy a budget to the next period."""
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class BudgetCopyPeriod(models.TransientModel):
    """A new draft budget for the period right after the source budget,
    with the same lines moved by whole months and an optional change of the
    planned amounts."""
    _name = 'budget.copy.period'
    _description = 'Plan Next Budget Period'

    source_budget_id = fields.Many2one('budget.budget', string="Copy From",
                                       required=True, readonly=True)
    name = fields.Char(string="New Budget", required=True)
    date_from = fields.Date(string="Starts On", required=True,
                            help="The new budget keeps the length of the source "
                                 "budget, in months.")
    date_to = fields.Date(string="Ends On", compute='_compute_date_to')
    change_percent = fields.Float(
        string="Change (%)", digits=(16, 2),
        help="Raise (positive) or lower (negative) every planned amount, "
             "e.g. 5 for +5%.")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        source = self.env['budget.budget'].browse(
            self.env.context.get('default_source_budget_id')
            or self.env.context.get('active_id')).exists()
        if source:
            start = source.date_to + timedelta(days=1)
            values.update({
                'source_budget_id': source.id,
                'date_from': start,
                'name': self._next_name(source.name, source.date_from.year, start.year),
            })
        return values

    @staticmethod
    def _next_name(name, old_year, new_year):
        """Name of the copy: the year in the name replaced by the new one
        (Operating Budget 2026 -> Operating Budget 2027), else the new year
        added."""
        if str(old_year) in name:
            return name.replace(str(old_year), str(new_year))
        return '%s %s' % (name, new_year)

    def _months_moved(self):
        """Whole months between the start of the source and the new start."""
        self.ensure_one()
        gap = relativedelta(self.date_from, self.source_budget_id.date_from)
        return gap.years * 12 + gap.months

    def _moved_date(self, day, end_of_period=False):
        """``day`` moved by the months between the two budgets; a period end
        on the last day of a month stays on the last day of the month."""
        months = self._months_moved()
        if end_of_period:
            return day + timedelta(days=1) + relativedelta(months=months) - timedelta(days=1)
        return day + relativedelta(months=months)

    @api.depends('source_budget_id', 'date_from')
    def _compute_date_to(self):
        for wizard in self:
            wizard.date_to = (wizard.source_budget_id and wizard.date_from
                              and wizard._moved_date(wizard.source_budget_id.date_to, True))

    def action_create_copy(self):
        self.ensure_one()
        source = self.source_budget_id
        if self.date_from.day != source.date_from.day:
            raise UserError(_("Start the new budget on day %s of a month, as the "
                              "source budget, so the lines move by whole months.",
                              source.date_from.day))
        factor = 1 + self.change_percent / 100.0
        if factor < 0:
            raise UserError(_("The change cannot lower the amounts below zero."))
        currency = source.currency_id
        budget = self.env['budget.budget'].create({
            'name': self.name,
            'date_from': self.date_from,
            'date_to': self.date_to,
            'creating_user_id': self.env.user.id,
            'company_id': source.company_id.id,
            'budget_line': [fields.Command.create({
                'general_budget_id': line.general_budget_id.id,
                'analytic_account_id': line.analytic_account_id.id,
                'date_from': self._moved_date(line.date_from),
                'date_to': self._moved_date(line.date_to, True),
                'phasing_method': line.phasing_method,
                'phasing_date': line.phasing_date and self._moved_date(line.phasing_date),
                'planned_amount': currency.round(line.planned_amount * factor),
            }) for line in source.budget_line],
        })
        budget.message_post(body=_("Copied from %(name)s, planned amounts changed by %(pct)s%%.",
                                   name=source.name, pct=self.change_percent))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'budget.budget',
            'res_id': budget.id, 'views': [(False, 'form')], 'target': 'current',
        }
