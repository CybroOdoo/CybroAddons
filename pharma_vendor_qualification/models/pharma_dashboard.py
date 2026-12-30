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

QUALIFICATION_OPEN_STATUSES = [
    'draft', 'questionnaire_sent', 'documents_received', 'audit_scheduled']


class PharmaDashboard(models.AbstractModel):
    """Vendor qualification figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_vendor(self, data, p):
        if not self._pd_can('pharma.avl', 'pharma.vendor.qualification'):
            return
        Avl = self.env['pharma.avl']
        Qualification = self.env['pharma.vendor.qualification']

        def avl_action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.avl', domain, res_id=res_id,
                xmlid='pharma_vendor_qualification.pharma_avl_action')

        approved = [('status', '=', 'approved')]
        lapsed = approved + [('expiry_date', '<', p['today'])]
        expiring = approved + [
            ('expiry_date', '>=', p['today']), ('expiry_date', '<=', p['in30'])]
        pending = [('status', 'in', ['under_review', 'pending_approval'])]
        in_progress = [('status', 'in', QUALIFICATION_OPEN_STATUSES)]
        lapsed_count = Avl.search_count(lapsed)

        if lapsed_count:
            oldest = Avl.search(lapsed, order='expiry_date asc', limit=1)
            self._pd_attention(
                data, p, self.env._('EXPIRED'), 'warn',
                self.env._('%s approved vendor entries are past their expiry date',
                  lapsed_count),
                avl_action(self.env._('Approved vendors past expiry'), lapsed),
                since=oldest.expiry_date, kind='overdue',
                action_label=self.env._('Requalify'))

        self._pd_widget(
            data, 'dispatch', 40, 'stats', self.env._('Vendors'), size='half', items=[
                self._pd_stat(
                    self.env._('Approved vendor entries'), Avl.search_count(approved),
                    action=avl_action(self.env._('Approved vendor list'), approved)),
                self._pd_stat(
                    self.env._('Approval past expiry'), lapsed_count, level='danger',
                    action=avl_action(self.env._('Approved vendors past expiry'), lapsed)),
                self._pd_stat(
                    self.env._('Approval expiring within 30 days'),
                    Avl.search_count(expiring), level='warn',
                    action=avl_action(self.env._('Vendor approvals expiring'), expiring)),
                self._pd_stat(
                    self.env._('Entries awaiting approval'), Avl.search_count(pending),
                    action=avl_action(self.env._('Vendor entries awaiting approval'), pending)),
                self._pd_stat(
                    self.env._('Qualifications in progress'),
                    Qualification.search_count(in_progress),
                    action=self._pd_action(
                        self.env._('Vendor qualifications in progress'),
                        'pharma.vendor.qualification', in_progress,
                        xmlid='pharma_vendor_qualification'
                              '.pharma_vendor_qualification_action')),
            ])

        upcoming = approved + [
            ('expiry_date', '>=', p['today']), ('expiry_date', '<=', p['in7'])]
        for entry in Avl.search(upcoming, order='expiry_date asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — vendor approval expires', entry.display_name),
                entry.expiry_date, avl_action(entry.display_name, res_id=entry.id),
                kind=self.env._('Vendor'))
