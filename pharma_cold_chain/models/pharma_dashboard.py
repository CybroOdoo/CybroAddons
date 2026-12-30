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

import pytz

from odoo import api, models

# Excursions that still need work from the warehouse or from QA.
EXCURSION_OPEN_STATES = ['open', 'under_investigation', 'partially_released']
# Readings shown on the temperature chart of one monitoring point.
SERIES_LIMIT = 200


class PharmaDashboard(models.AbstractModel):
    """Cold chain figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_cold_chain(self, data, p):
        if self._pd_can('pharma.cold.excursion'):
            self._pd_cold_excursions(data, p)
        if self._pd_can('pharma.cold.monitoring.point'):
            self._pd_cold_points(data, p)

    @api.model
    def _pd_cold_excursions(self, data, p):
        _ = self.env._
        Excursion = self.env['pharma.cold.excursion']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.cold.excursion', domain, res_id=res_id,
                xmlid='pharma_cold_chain.pharma_cold_excursion_action')

        open_domain = [('state', 'in', EXCURSION_OPEN_STATES)]
        # Each open excursion stays in the "Needs attention" queue; the tab
        # no longer repeats them as a list or as per-state figures.
        for exc in Excursion.search(open_domain, order='started_on asc', limit=8):
            place = exc.point_id.display_name or exc.location_id.display_name or ''
            self._pd_attention(
                data, p, self.env._('EXCURSION'), 'danger',
                self.env._('%(name)s — %(place)s, %(low).1f to %(high).1f °C '
                  '(limits %(min).1f to %(max).1f °C), %(minutes)s min',
                  name=exc.display_name, place=place,
                  low=exc.min_temp, high=exc.max_temp,
                  min=exc.limit_min, max=exc.limit_max,
                  minutes=round(exc.duration_minutes or 0)),
                action(exc.display_name, res_id=exc.id),
                since=exc.started_on, kind='ago', action_label=self.env._('Investigate'))

        if self._pd_can('pharma.cold.hold.line'):
            held = [('state', '=', 'held')]
            self._pd_now(
                data, 30, self.env._('Stock On Temp Hold'),
                self.env['pharma.cold.hold.line'].search_count(held),
                self._pd_action(
                    self.env._('Stock on temperature hold'), 'pharma.cold.hold.line', held,
                    xmlid='pharma_cold_chain.pharma_cold_hold_line_action'),
                hint=self.env._('lines awaiting QA disposition'))

    @api.model
    def _pd_cold_points(self, data, p):
        _ = self.env._
        Point = self.env['pharma.cold.monitoring.point']
        xmlid = 'pharma_cold_chain.pharma_cold_monitoring_point_action'

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.cold.monitoring.point', domain, res_id=res_id,
                xmlid=xmlid)

        items = [self._pd_stat(
            self.env._('Total monitoring points'), Point.search_count([]),
            action=action(self.env._('Monitoring points'), []))]
        if self._pd_can('pharma.cold.excursion'):
            open_excursions = [('state', 'in', EXCURSION_OPEN_STATES)]
            Excursion = self.env['pharma.cold.excursion']
            items.append(self._pd_stat(
                self.env._('Open excursions'), Excursion.search_count(open_excursions),
                level='danger',
                sub=self.env._('%s still out of range', Excursion.search_count(
                    open_excursions + [('ended_on', '=', False)])),
                action=self._pd_action(
                    self.env._('Open Excursions'), 'pharma.cold.excursion', open_excursions,
                    xmlid='pharma_cold_chain.pharma_cold_excursion_action')))
        self._pd_widget(
            data, 'cold_chain', 10, 'stats', self.env._('Monitoring points'), size='third',
            stack=True, items=items)

        offline = Point.search(
            [('state', '=', 'offline')], order='last_reading_on asc', limit=5)
        for point in offline:
            self._pd_attention(
                data, p, self.env._('OFFLINE'), 'warn',
                self.env._('%s — no temperature reading received', point.display_name),
                action(point.display_name, res_id=point.id),
                since=point.last_reading_on, kind='ago', action_label=self.env._('Check'))

        # Worst points first, so the chart opens on the one that matters.
        rank = {'excursion': 0, 'warning': 1, 'offline': 2, 'ok': 3}
        points = Point.search([], limit=60).sorted(
            lambda point: (rank.get(point.state, 4), point.display_name or ''))
        if points:
            self._pd_widget(
                data, 'cold_chain', 20, 'temperature', self.env._('Temperature trend'),
                size='wide', points=[{
                    'id': point.id,
                    'name': point.display_name,
                    'state': point.state,
                } for point in points])

    @api.model
    def get_temperature_series(self, point_id):
        """Latest readings of one monitoring point with its own limits."""
        _ = self.env._
        point = self.env['pharma.cold.monitoring.point'].browse(point_id).exists()
        empty = {'labels': [], 'values': [], 'has_data': False}
        if not point or not self._pd_can('pharma.temperature.reading'):
            return empty
        readings = self.env['pharma.temperature.reading'].search(
            [('point_id', '=', point.id)], order='read_on desc, id desc',
            limit=SERIES_LIMIT).sorted(lambda r: (r.read_on, r.id))
        if not readings:
            return empty
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        first, last = readings[0], readings[-1]
        same_day = last.read_on - first.read_on < timedelta(hours=24)
        fmt = '%H:%M' if same_day else '%d %b %H:%M'
        out_of_range = [r for r in readings if r.status == 'out_of_range']
        return {
            'has_data': True,
            'labels': [
                pytz.utc.localize(r.read_on).astimezone(tz).strftime(fmt)
                for r in readings],
            'values': [r.value for r in readings],
            'limit_min': last.limit_min,
            'limit_max': last.limit_max,
            'alert_min': last.alert_min,
            'alert_max': last.alert_max,
            'summary': self.env._(
                '%(count)s latest readings · limits %(min).1f to %(max).1f °C · '
                '%(out)s out of range',
                count=len(readings), min=last.limit_min, max=last.limit_max,
                out=len(out_of_range)),
            'action': self._pd_action(
                self.env._('Readings — %s', point.display_name),
                'pharma.temperature.reading', [('point_id', '=', point.id)],
                xmlid='pharma_cold_chain.pharma_temperature_reading_action'),
        }
