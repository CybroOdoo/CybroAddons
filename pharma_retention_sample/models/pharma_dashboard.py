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
    """Retention sample due dates of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_retention(self, data, p):
        if not self._pd_can('pharma.retention.sample'):
            return
        _ = self.env._
        Sample = self.env['pharma.retention.sample']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.retention.sample', domain, res_id=res_id,
                xmlid='pharma_retention_sample.pharma_retention_sample_action')

        retained = [('state', '=', 'retained')]
        # No widget on the Compliance tab: examinations due this week are
        # listed under "Due This Week".
        upcoming = retained + [
            ('next_exam_date', '>=', p['today']), ('next_exam_date', '<=', p['in7'])]
        for sample in Sample.search(upcoming, order='next_exam_date asc', limit=8):
            self._pd_due(
                data, p, _('%s — retention sample examination', sample.display_name),
                sample.next_exam_date, action(sample.display_name, res_id=sample.id),
                kind=_('Retention'))
