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

from odoo import fields, models

FREQUENCY_STEP = {'weekly': {'weeks': 1}, 'monthly': {'months': 1},
                  'quarterly': {'months': 3}, 'yearly': {'years': 1}}


class AccountCashPlanLine(models.Model):
    """A cash movement expected but not invoiced yet (rent, salaries, a
    loan instalment...), for the Cash Forecast: a signed amount
    (positive in, negative out) on a date, repeated a number of times."""
    _name = 'account.cash.plan.line'
    _description = 'Planned Cash Movement'
    _order = 'date, id'

    name = fields.Char(string="Label", required=True)
    active = fields.Boolean(default=True)
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
    amount = fields.Monetary(
        string="Amount", required=True, currency_field='currency_id',
        help="Positive for money coming in, negative for money going out.")
    frequency = fields.Selection(
        [('once', 'Once'), ('weekly', 'Weekly'), ('monthly', 'Monthly'),
         ('quarterly', 'Quarterly'), ('yearly', 'Yearly')],
        string="Repeat", required=True, default='once')
    occurrences = fields.Integer(string="Times", default=1,
                                 help="How many times the movement happens.")
    partner_id = fields.Many2one('res.partner', string="Partner")
    account_id = fields.Many2one('account.account', string="Account", check_company=True,
                                 help="What the movement is for (information).")
    note = fields.Text(string="Notes")
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')

    _occurrences_positive = models.Constraint(
        'CHECK (occurrences >= 1)', 'A planned movement happens at least once.')

    def _dates(self):
        """Dates of the movement: the date, then one per repeat."""
        self.ensure_one()
        if self.frequency == 'once':
            return [self.date]
        step = FREQUENCY_STEP[self.frequency]
        return [self.date + relativedelta(**{unit: count * index for unit, count in step.items()})
                for index in range(self.occurrences)]
