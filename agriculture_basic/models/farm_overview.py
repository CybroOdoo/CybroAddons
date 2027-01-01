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
from datetime import timedelta

from odoo import api, fields, models

from .field_activity import OPEN_STATES as OPEN_ACTIVITY_STATES

HARVEST_DUE_DAYS = 30
HARVEST_DUE_LIMIT = 10
OPEN_CYCLE_STATES = ('confirmed', 'growing')


class AgricultureFarmOverview(models.AbstractModel):
    """#66 The figures of the Farm Overview dashboard.

    Everything is read with the rights of the user, so farm users only get the farms assigned to them."""
    _name = 'agriculture.farm.overview'
    _inherit = ['agriculture.dashboard.mixin']
    _description = 'Farm Overview Dashboard'

    @api.readonly
    @api.model
    def get_data(self, **filters):
        """The figures of the chosen farm, crop, plot and period; see _get_scope() for the filters.

        What lies on the farm is shown as it is now, the harvests and the money follow the period."""
        scope = self._get_scope(**filters)
        today = fields.Date.context_today(self)
        return {
            **self._get_filter_data(scope),
            'farm_count': len(scope['farms']),
            'land': self._get_land(scope),
            'cycles': self._get_cycles(scope['cycle_domain']),
            'activities': self._get_activities(scope['cycle_domain'], today),
            'harvests_due': self._get_harvests_due(scope['cycle_domain'], today),
            'harvested': self._get_harvested(scope),
            'finance': self._get_finance(scope),
            'livestock': self._get_livestock(scope['farm_domain']) if scope['with_livestock'] else False,
        }

    def _count_by_state(self, model, domain, states=None, area=False):
        """[{label, count, area}] for every status, in the order of the status field."""
        groups = self.env[model]._read_group(
            domain, ['state'], ['__count'] + (['area:sum'] if area else []))
        found = {group[0]: group[1:] for group in groups}
        labels = self.env[model]._fields['state']._description_selection(self.env)
        return [{
            'key': state,
            'label': label,
            'count': found.get(state, (0, 0.0))[0],
            'area': found.get(state, (0, 0.0))[1] if area else 0.0,
        } for state, label in labels if not states or state in states]

    def _get_land(self, scope):
        """The plots do not depend on the crop, what grows on them does."""
        domain = scope['farm_domain'] + ([('id', '=', scope['plot'].id)] if scope['plot'] else [])
        statuses = self._count_by_state('agriculture.plot', domain, area=True)
        [(area_used, plots_used)] = self.env['agriculture.crop.cycle']._read_group(
            scope['cycle_domain'] + [('state', 'in', OPEN_CYCLE_STATES)], [], ['area:sum', 'plot_id:count_distinct'])
        by_state = {status['key']: status for status in statuses}
        return {
            'statuses': statuses,
            'plot_count': sum(status['count'] for status in statuses),
            'area': sum(status['area'] for status in statuses),
            'area_used': area_used or 0.0,
            'plots_used': plots_used,
            'plots_free': by_state['available']['count'],
        }

    def _get_cycles(self, domain):
        statuses = self._count_by_state(
            'agriculture.crop.cycle', domain, ('draft', 'confirmed', 'growing', 'harvested', 'closed'))
        return {
            'statuses': statuses,
            'open_count': sum(s['count'] for s in statuses if s['key'] in OPEN_CYCLE_STATES),
            'growing_count': sum(s['count'] for s in statuses if s['key'] == 'growing'),
        }

    def _get_activities(self, domain, today):
        """Field activities still to do."""
        Activity = self.env['agriculture.field.activity']
        domain = domain + [('state', 'in', OPEN_ACTIVITY_STATES)]
        return {
            'open_count': Activity.search_count(domain),
            'late_count': Activity.search_count(domain + [('date_planned', '<', today)]),
        }

    def _get_harvests_due(self, domain, today):
        """Crop cycles to harvest in the next days, the late ones first."""
        Cycle = self.env['agriculture.crop.cycle']
        domain = domain + [
            ('state', 'in', OPEN_CYCLE_STATES),
            ('date_harvest_planned', '<=', today + timedelta(days=HARVEST_DUE_DAYS)),
        ]
        cycles = Cycle.search(domain, order='date_harvest_planned, id', limit=HARVEST_DUE_LIMIT)
        return {
            'days': HARVEST_DUE_DAYS,
            'count': Cycle.search_count(domain),
            'late_count': Cycle.search_count(domain + [('date_harvest_planned', '<', today)]),
            'lines': [{
                'id': cycle.id,
                'name': cycle.name,
                'crop': cycle.crop_id.name,
                'plot': cycle.plot_id.display_name,
                'date': fields.Date.to_string(cycle.date_harvest_planned),
                'days': (cycle.date_harvest_planned - today).days,
            } for cycle in cycles],
        }

    def _get_harvested(self, scope):
        """Saleable quantity harvested in the period. Per crop, because each crop has its own unit."""
        groups = self.env['agriculture.harvest']._read_group(
            scope['cycle_domain'] + self._get_period_domain(scope) + [('state', '=', 'done')],
            ['crop_id'], ['good_qty:sum', '__count'])
        lines = [{
            'id': crop.id,
            'crop': crop.name,
            'quantity': quantity,
            'uom': crop.sudo().product_tmpl_id.uom_id.name or '',
            'count': count,
        } for crop, quantity, count in groups]
        return sorted(lines, key=lambda line: line['crop'])

    def _get_finance(self, scope):
        """Cost, revenue and profit posted in the period on the crop cycles and batches."""
        accounts = self._get_analytic_accounts(scope)
        # sudo: farm users see these totals on the records themselves, without rights on analytic lines
        AnalyticLine = self.env['account.analytic.line'].sudo()
        cost, revenue = AnalyticLine._read_group(
            AnalyticLine._agri_account_domain(accounts) + self._get_period_domain(scope),
            [], ['agri_cost:sum', 'agri_revenue:sum'])[0]
        cost, revenue = cost or 0.0, revenue or 0.0
        return {'cost': cost, 'revenue': revenue, 'profit': revenue - cost}

    def _get_livestock(self, domain):
        flocks = self.env['agriculture.flock'].search(domain + [('state', '=', 'running')])
        animals = {}
        for flock in flocks:
            animals[flock.species] = animals.get(flock.species, 0) + flock.current_count
        species = self.env['agriculture.flock']._fields['species']._description_selection(self.env)
        return {
            'batch_count': len(flocks),
            'animal_count': sum(animals.values()),
            'species': [{'key': key, 'label': label, 'count': animals[key]}
                        for key, label in species if key in animals],
        }
