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
    """Equipment figures of the pharma overview dashboard.

    All of them are current positions, so the selected period never applies.
    """
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_equipment(self, data, p):
        if not self._pd_can('maintenance.equipment'):
            return
        Equipment = self.env['maintenance.equipment']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'maintenance.equipment', domain, res_id=res_id,
                xmlid='pharma_equipment_maintenance.pharma_equipment_action')

        overdue = [('calibration_state', '=', 'overdue')]
        expired = [('qualification_state', '=', 'expired')]
        overdue_count = Equipment.search_count(overdue)

        for eq in Equipment.search(
                overdue, order='next_calibration_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('OVERDUE'), 'danger',
                self.env._('%s — calibration overdue', eq.display_name),
                action(eq.display_name, res_id=eq.id),
                since=eq.next_calibration_date, kind='overdue',
                action_label=self.env._('Calibrate'))
        for eq in Equipment.search(
                expired, order='requalification_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('EXPIRED'), 'danger',
                self.env._('%s — qualification expired', eq.display_name),
                action(eq.display_name, res_id=eq.id),
                since=eq.requalification_date, kind='overdue',
                action_label=self.env._('Requalify'))

        # Two figures only; overdue calibration and expired qualification
        # are also raised one by one in the "Needs attention" queue.
        calibration_due = [('calibration_state', 'in', ['due_soon', 'overdue'])]
        items = []
        if self._pd_can('maintenance.request'):
            under_maintenance = [
                ('pharma_state', 'in', ['new', 'in_progress']),
                ('archive', '=', False)]
            items.append(self._pd_stat(
                self.env._('Under maintenance'),
                self.env['maintenance.request'].search_count(under_maintenance),
                level='warn',
                action=self._pd_action(
                    self.env._('Maintenance in progress'), 'maintenance.request',
                    under_maintenance,
                    xmlid='pharma_equipment_maintenance'
                          '.pharma_maintenance_request_action')))
        items.append(self._pd_stat(
            self.env._('Calibration due'), Equipment.search_count(calibration_due),
            level='danger' if overdue_count else 'warn',
            sub=self.env._('%s overdue', overdue_count),
            action=action(self.env._('Calibration due or overdue'), calibration_due)))
        self._pd_widget(
            data, 'compliance', 10, 'stats', self.env._('Equipment'),
            size='third', stack=True, items=items)

        upcoming = [
            ('calibration_state', 'in', ['ok', 'due_soon']),
            ('next_calibration_date', '>=', p['today']),
            ('next_calibration_date', '<=', p['in7']),
        ]
        for eq in Equipment.search(
                upcoming, order='next_calibration_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — calibration', eq.display_name),
                eq.next_calibration_date, action(eq.display_name, res_id=eq.id),
                kind=self.env._('Calibration'))
        requalification = [
            ('qualification_state', 'in', ['qualified', 'requalification_due']),
            ('requalification_date', '>=', p['today']),
            ('requalification_date', '<=', p['in7']),
        ]
        for eq in Equipment.search(
                requalification, order='requalification_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — requalification', eq.display_name),
                eq.requalification_date, action(eq.display_name, res_id=eq.id),
                kind=self.env._('Qualification'))
