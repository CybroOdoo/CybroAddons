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
    """SOP and training figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_sop_training(self, data, p):
        items = []
        if self._pd_can('pharma.training'):
            items += self._pd_trainings(data, p)
        if self._pd_can('pharma.sop'):
            items += self._pd_sops(data, p)
        if items:
            self._pd_widget(
                data, 'compliance', 20, 'stats', self.env._('Training and SOPs'),
                size='half', items=items)

    @api.model
    def _pd_trainings(self, data, p):
        Training = self.env['pharma.training']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.training', domain, res_id=res_id,
                xmlid='pharma_sop_training.pharma_training_action')

        by_status = dict(Training._read_group([], ['status'], ['__count']))
        total = sum(by_status.values())
        passed = by_status.get('passed', 0)
        expiring = [
            ('status', '=', 'passed'), ('expiry_date', '>=', p['today']),
            ('expiry_date', '<=', p['in30'])]
        expired = [('status', '=', 'expired')]
        if by_status.get('expired'):
            self._pd_attention(
                data, p, self.env._('EXPIRED'), 'warn',
                self.env._('%s training record(s) expired — regulated actions are blocked '
                  'for these employees', by_status['expired']),
                action(self.env._('Expired trainings'), expired), action_label=self.env._('Review'))

        soon = [
            ('status', '=', 'passed'), ('expiry_date', '>=', p['today']),
            ('expiry_date', '<=', p['in7'])]
        for training in Training.search(soon, order='expiry_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — training expires', training.display_name),
                training.expiry_date,
                action(training.display_name, res_id=training.id),
                kind=self.env._('Training'))

        return [
            self._pd_stat(
                self.env._('Trainings expired'), by_status.get('expired', 0), level='danger',
                action=action(self.env._('Expired trainings'), expired)),
            self._pd_stat(
                self.env._('Trainings failed'), by_status.get('failed', 0), level='warn',
                action=action(self.env._('Failed trainings'), [('status', '=', 'failed')])),
            self._pd_stat(
                self.env._('Trainings pending'), by_status.get('pending', 0),
                action=action(self.env._('Pending trainings'), [('status', '=', 'pending')])),
            self._pd_stat(
                self.env._('Trainings expiring within 30 days'),
                Training.search_count(expiring), level='warn',
                action=action(self.env._('Trainings expiring within 30 days'), expiring)),
            self._pd_stat(
                self.env._('Training compliance'),
                '%d%%' % round(passed * 100 / total) if total else '—',
                sub=self.env._('%(passed)s of %(total)s records valid',
                      passed=passed, total=total)),
        ]

    @api.model
    def _pd_sops(self, data, p):
        Sop = self.env['pharma.sop']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.sop', domain, res_id=res_id,
                xmlid='pharma_sop_training.pharma_sop_action')

        effective = [('status', '=', 'effective')]
        review_overdue = effective + [('review_due_date', '<', p['today'])]
        in_review = [('status', 'in', ['draft', 'review'])]
        for sop in Sop.search(review_overdue, order='review_due_date asc', limit=3):
            self._pd_attention(
                data, p, self.env._('OVERDUE'), 'warn',
                self.env._('%s — periodic SOP review overdue', sop.display_name),
                action(sop.display_name, res_id=sop.id),
                since=sop.review_due_date, kind='overdue',
                action_label=self.env._('Open SOP'))
        upcoming = effective + [
            ('review_due_date', '>=', p['today']),
            ('review_due_date', '<=', p['in7'])]
        for sop in Sop.search(upcoming, order='review_due_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — SOP review', sop.display_name),
                sop.review_due_date, action(sop.display_name, res_id=sop.id),
                kind=self.env._('SOP'))
        return [
            self._pd_stat(
                self.env._('SOP reviews overdue'), Sop.search_count(review_overdue),
                level='warn', action=action(self.env._('SOP reviews overdue'), review_overdue)),
            self._pd_stat(
                self.env._('SOPs in draft or review'), Sop.search_count(in_review),
                action=action(self.env._('SOPs in draft or review'), in_review)),
        ]
