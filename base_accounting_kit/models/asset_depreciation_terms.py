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
"""Depreciation terms shared by the asset models (types) and the assets
: an annual rate instead of a count or factor, and when the
depreciation starts."""
import math

from odoo import api, fields, models

DEPRECIATION_METHODS = [
    ('linear', 'Straight Line'),
    ('degressive', 'Declining'),
    ('declining_to_linear', 'Declining, then Straight Line'),
]
START_POLICIES = [
    ('period', 'Start of the period'),
    ('prorata', 'Acquisition date (pro rata)'),
    ('next_period', 'Start of the next period'),
]


class AssetDepreciationTerms(models.AbstractModel):
    _name = 'asset.depreciation.terms'
    _description = 'Asset Depreciation Terms'

    annual_rate = fields.Float(
        string="Annual Rate (%)", digits=(5, 2),
        help="Share of the value depreciated per year. Straight line: sets the "
             "number of entries; declining: sets the declining factor of a period.")
    start_next_period = fields.Boolean(
        string="Start Next Period",
        help="The first depreciation is for the period after the acquisition.")
    start_policy = fields.Selection(
        START_POLICIES, string="Depreciation Starts",
        compute='_compute_start_policy', inverse='_inverse_start_policy',
        help="Start of the period: a full first period from its start (month or "
             "fiscal year). Acquisition date: the first period counts from the "
             "acquisition date, pro rata. Next period: nothing for the period of "
             "the acquisition.")

    @api.depends('prorata', 'start_next_period')
    def _compute_start_policy(self):
        for record in self:
            record.start_policy = 'prorata' if record.prorata else (
                'next_period' if record.start_next_period else 'period')

    def _inverse_start_policy(self):
        for record in self:
            record.prorata = record.start_policy == 'prorata'
            record.start_next_period = record.start_policy == 'next_period'

    @api.onchange('annual_rate', 'method', 'method_period')
    def _onchange_annual_rate(self):
        """Annual rate -> number of entries (straight line) or the factor of
        one period (declining methods)."""
        if self.annual_rate <= 0 or not self.method_period:
            return
        if self.method == 'linear':
            self.method_time = 'number'
            self.method_number = max(1, math.ceil(
                round(100.0 / self.annual_rate * 12 / self.method_period, 6)))
        else:
            self.method_progress_factor = min(
                1.0, self.annual_rate / 100.0 * self.method_period / 12)
