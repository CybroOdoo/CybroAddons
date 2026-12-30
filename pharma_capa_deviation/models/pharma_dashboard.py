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
from odoo import api, models


class PharmaDashboard(models.AbstractModel):
    """Deviation and CAPA figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_capa_deviation(self, data, p):
        if self._pd_can('pharma.deviation'):
            self._pd_deviations(data, p)
        if self._pd_can('pharma.capa'):
            self._pd_capas(data, p)

    @api.model
    def _pd_deviations(self, data, p):
        Deviation = self.env['pharma.deviation']
        xmlid = 'pharma_capa_deviation.pharma_deviation_action'

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.deviation', domain, res_id=res_id, xmlid=xmlid)

        open_domain = [('status', '!=', 'closed')]
        overdue = open_domain + [('deadline_date', '<', p['today'])]
        by_class = dict(Deviation._read_group(
            open_domain, ['classification'], ['__count']))
        overdue_count = Deviation.search_count(overdue)

        self._pd_now(
            data, 40, self.env._('Overdue Deviations'), overdue_count,
            action(self.env._('Overdue Deviations'), overdue),
            hint=self.env._('past their closure deadline'))

        critical = open_domain + [('classification', '=', 'critical')]
        for dev in Deviation.search(critical, order='create_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('CRITICAL'), 'danger',
                self.env._('%(name)s — critical deviation%(lot)s',
                  name=dev.display_name,
                  lot=dev.lot_id and self.env._(', lot %s', dev.lot_id.name) or ''),
                action(dev.display_name, res_id=dev.id),
                since=dev.raised_on or dev.create_date, action_label=self.env._('Review'))
        late = overdue + [('classification', '!=', 'critical')]
        for dev in Deviation.search(late, order='deadline_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('OVERDUE'), 'danger',
                self.env._('%(name)s — deviation past its closure deadline',
                  name=dev.display_name),
                action(dev.display_name, res_id=dev.id),
                since=dev.deadline_date, kind='overdue', action_label=self.env._('Review'))

        classes = [
            ('critical', self.env._('Critical'), 'danger'),
            ('major', self.env._('Major'), 'gold'),
            ('minor', self.env._('Minor'), 'aqua'),
        ]
        # Open deviations by classification: a proportion, so a doughnut.
        # The overdue count lives in the "Overdue Deviations" Now tile.
        self._pd_widget(
            data, 'quality', 5, 'chart', self.env._('Open deviations by classification'),
            size='third', chart_type='doughnut',
            labels=[label for _key, label, _color in classes],
            datasets=[{
                'label': self.env._('Open deviations'),
                'colors': [color for _key, _label, color in classes],
                'data': [by_class.get(key, 0) for key, _label, _color in classes],
            }],
            actions=[
                action(
                    self.env._('Open deviations — %s', label),
                    open_domain + [('classification', '=', key)])
                for key, label, _color in classes],
            empty=self.env._('No open deviation'))

        upcoming = open_domain + [
            ('deadline_date', '>=', p['today']), ('deadline_date', '<=', p['in7'])]
        for dev in Deviation.search(upcoming, order='deadline_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — deviation closure', dev.display_name),
                dev.deadline_date, action(dev.display_name, res_id=dev.id),
                kind=self.env._('Deviation'))

    @api.model
    def _pd_capas(self, data, p):
        Capa = self.env['pharma.capa']
        xmlid = 'pharma_capa_deviation.pharma_capa_action'

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.capa', domain, res_id=res_id, xmlid=xmlid)

        open_domain = [('status', '!=', 'closed')]
        overdue = open_domain + [('due_date', '<', p['today'])]
        by_status = dict(Capa._read_group(open_domain, ['status'], ['__count']))
        overdue_count = Capa.search_count(overdue)

        self._pd_now(
            data, 50, self.env._('Overdue CAPA'), overdue_count,
            action(self.env._('Overdue CAPA'), overdue),
            hint=self.env._('past their due date'))
        for capa in Capa.search(overdue, order='due_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('OVERDUE'), 'danger',
                self.env._('%(name)s — CAPA past its due date%(owner)s',
                  name=capa.display_name,
                  owner=capa.assigned_to and self.env._(', owner %s', capa.assigned_to.name) or ''),
                action(capa.display_name, res_id=capa.id),
                since=capa.due_date, kind='overdue', action_label=self.env._('Review'))

        closed = self._pd_period(p, 'closed_on') + [('status', '=', 'closed')]
        closed_capas = Capa.search(closed)
        days = [
            (capa.closed_on - capa.create_date).days
            for capa in closed_capas if capa.closed_on and capa.create_date]
        self._pd_widget(
            data, 'quality', 72, 'stats', self.env._('CAPA'), size='third', items=[
                self._pd_stat(
                    self.env._('Open'), by_status.get('open', 0),
                    action=action(self.env._('CAPA — open'), [('status', '=', 'open')])),
                self._pd_stat(
                    self.env._('In progress'), by_status.get('in_progress', 0),
                    action=action(
                        self.env._('CAPA — in progress'), [('status', '=', 'in_progress')])),
                self._pd_stat(
                    self.env._('Verified, awaiting closure'), by_status.get('verified', 0),
                    action=action(
                        self.env._('CAPA — verified'), [('status', '=', 'verified')])),
                self._pd_stat(
                    self.env._('Closed in period'), len(closed_capas),
                    action=action(self.env._('CAPA closed in period'), closed),
                    sub=days and self.env._('in the period, %d days on average',
                                   round(sum(days) / len(days)))
                    or self.env._('in the period')),
            ])

        upcoming = open_domain + [
            ('due_date', '>=', p['today']), ('due_date', '<=', p['in7'])]
        for capa in Capa.search(upcoming, order='due_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — CAPA due', capa.display_name),
                capa.due_date, action(capa.display_name, res_id=capa.id),
                kind=self.env._('CAPA'))
