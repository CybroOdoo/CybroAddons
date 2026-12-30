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

from odoo import api, models

# A batch waiting longer than this for its QA release is flagged.
RELEASE_WAIT_DAYS = 10


class PharmaDashboard(models.AbstractModel):
    """Batch release figures of the pharma overview dashboard: the "Awaiting
    QA Release" Now tile and the releases waiting too long."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_release(self, data, p):
        if not self._pd_can('pharma.qa.release'):
            return
        Release = self.env['pharma.qa.release']

        def release_action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.qa.release', domain, res_id=res_id,
                xmlid='pharma_traceability_coa.pharma_qa_release_action')

        waiting = [('state', '=', 'draft')]
        waiting_count = Release.search_count(waiting)
        self._pd_now(
            data, 60, self.env._('Awaiting QA Release'), waiting_count,
            release_action(self.env._('Awaiting QA Release'), waiting), level='warn')

        stale = waiting + [
            ('create_date', '<', p['now'] - timedelta(days=RELEASE_WAIT_DAYS))]
        for release in Release.search(stale, order='create_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('RELEASE'), 'warn',
                self.env._('%(name)s — %(product)s (%(lot)s) waiting for QA release',
                  name=release.display_name,
                  product=release.product_id.display_name or self.env._('no product'),
                  lot=release.lot_id.name or self.env._('no lot')),
                release_action(release.display_name, res_id=release.id),
                since=release.create_date, action_label=self.env._('Review'))
