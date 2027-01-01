# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import date_utils
from odoo.tools.misc import format_date

PERIODS = ('month', 'quarter', 'year', 'all')
PERIOD_STEPS = {
    'month': relativedelta(months=1), 'quarter': relativedelta(months=3), 'year': relativedelta(years=1)}


class AgricultureDashboardMixin(models.AbstractModel):
    """What the dashboards share: the filters at the top, and the records the figures are about."""
    _name = 'agriculture.dashboard.mixin'
    _description = 'Agriculture Dashboard Mixin'

    @api.model
    def _get_scope(self, farm_id=False, crop_id=False, crop_type=False, plot_id=False, period='year', date=False):
        """Read the filters. A choice that no longer fits, or that the user cannot see, is dropped."""
        company = self.env.company
        farms = self.env['agriculture.farm'].search([('company_id', '=', company.id)])
        farm = farms.filtered(lambda f: f.id == farm_id)
        plots = self.env['agriculture.plot'].search([('farm_id', '=', farm.id)]) if farm else (
            self.env['agriculture.plot'])
        plot = plots.filtered(lambda p: p.id == plot_id)
        crops = self.env['agriculture.crop'].search([('company_id', 'in', [False, company.id])])
        if crop_type in dict(crops._fields['crop_type'].selection):
            crops = crops.filtered(lambda c: c.crop_type == crop_type)
        else:
            crop_type = False
        crop = crops.filtered(lambda c: c.id == crop_id)
        selected = farm or farms
        farm_domain = [('farm_id', 'in', selected.ids)]
        plot_domain = [('plot_id', '=', plot.id)] if plot else []
        crop_domain = []
        if crop:
            crop_domain = [('crop_id', '=', crop.id)]
        elif crop_type:
            crop_domain = [('crop_id.crop_type', '=', crop_type)]
        return {
            'all_farms': farms, 'farm': farm, 'farms': selected, 'plots': plots, 'plot': plot,
            'crops': crops, 'crop': crop, 'crop_type': crop_type,
            'farm_domain': farm_domain,
            # for the crop cycles and everything that hangs on them: they share the names of these fields
            'cycle_domain': farm_domain + plot_domain + crop_domain,
            # animals have no crop and no plot
            'with_livestock': self._has_livestock() and not (plot_domain or crop_domain),
            'period': self._get_period(period, date),
        }

    @api.model
    def _get_period(self, period, date=False):
        """The month, quarter or year around a date, and the dates that lead to the one before and after."""
        period = period if period in PERIODS else 'year'
        if period == 'all':
            return {'key': period, 'label': self.env._("All dates"), 'start': False, 'end': False}
        today = fields.Date.context_today(self)
        date = fields.Date.to_date(date) or today
        start, end = date_utils.start_of(date, period), date_utils.end_of(date, period)
        return {
            'key': period,
            'label': format_date(self.env, start, date_format={
                'month': 'MMMM yyyy', 'quarter': 'QQQ yyyy', 'year': 'yyyy'}[period]),
            'start': start,
            'end': end,
            'previous': start - PERIOD_STEPS[period],
            'next': start + PERIOD_STEPS[period],
            'is_current': start <= today <= end,
        }

    @api.model
    def _get_period_domain(self, scope):
        period = scope['period']
        return [('date', '>=', period['start']), ('date', '<=', period['end'])] if period['start'] else []

    @api.model
    def _get_filter_data(self, scope):
        """What the filter bar shows."""
        crop_types = self.env['agriculture.crop']._fields['crop_type']._description_selection(self.env)
        period = scope['period']
        return {
            'farms': [{'id': farm.id, 'name': farm.name} for farm in scope['all_farms']],
            'farm_id': scope['farm'].id,
            'crops': [{'id': crop.id, 'name': crop.name} for crop in scope['crops']],
            'crop_id': scope['crop'].id,
            'crop_types': [{'id': key, 'name': label} for key, label in crop_types],
            'crop_type': scope['crop_type'],
            'plots': [{'id': plot.id, 'name': plot.name} for plot in scope['plots']],
            'plot_id': scope['plot'].id,
            'period': {name: fields.Date.to_string(value) if hasattr(value, 'year') else value
                       for name, value in period.items()},
            'company': self.env.company.name,
            'currency_id': self.env.company.currency_id.id,
        }

    @api.model
    def _has_livestock(self):
        return self.env.user.has_group('agriculture_basic.group_feature_livestock')

    @api.model
    def _get_analytic_accounts(self, scope):
        """Accounts of the crop cycles, and of the livestock batches when they are part of the choice."""
        Cycle = self.env['agriculture.crop.cycle'].with_context(active_test=False)
        accounts = Cycle.search(scope['cycle_domain']).analytic_account_id
        if scope['with_livestock']:
            Flock = self.env['agriculture.flock'].with_context(active_test=False)
            accounts |= Flock.search(scope['farm_domain']).analytic_account_id
        return accounts
