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
    """Customer license figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_distribution(self, data, p):
        if not self._pd_can('customer'):
            return
        Customer = self.env['customer']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'customer', domain, res_id=res_id,
                xmlid='pharma_distribution.action_approved_customer_registration')

        approved = [('state', '=', 'approved')]
        expired = approved + [('is_license_expired', '=', True)]
        expiring = approved + [
            ('is_license_expired', '=', False),
            ('is_license_expiring_soon', '=', True)]
        expired_count = Customer.search_count(expired)

        for customer in Customer.search(
                expired, order='earliest_license_expiry asc', limit=5):
            self._pd_attention(
                data, p, self.env._('BLOCKED'), 'danger',
                self.env._('%s — customer license expired, sales and dispatch are blocked',
                  customer.display_name),
                action(customer.display_name, res_id=customer.id),
                since=customer.earliest_license_expiry, kind='overdue',
                action_label=self.env._('Renew'))

        # An expired license blocks sales and dispatch: the card then moves
        # to the priority area at the top of the page.
        self._pd_widget(
            data, 'dispatch', 15, 'stats', self.env._('Customer licenses'), size='third',
            top=expired_count > 0, items=[
                self._pd_stat(
                    self.env._('Approved customers'), Customer.search_count(approved),
                    action=action(self.env._('Approved customers'), approved)),
                self._pd_stat(
                    self.env._('License expired'), expired_count, level='danger',
                    sub=self.env._('%s expiring soon', Customer.search_count(expiring)),
                    action=action(self.env._('Customers with an expired license'), expired)),
            ])

        upcoming = approved + [
            ('earliest_license_expiry', '>=', p['today']),
            ('earliest_license_expiry', '<=', p['in7'])]
        for customer in Customer.search(
                upcoming, order='earliest_license_expiry asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — license expires', customer.display_name),
                customer.earliest_license_expiry,
                action(customer.display_name, res_id=customer.id),
                kind=self.env._('License'))
