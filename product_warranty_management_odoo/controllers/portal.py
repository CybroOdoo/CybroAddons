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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request


class PortalAccount(CustomerPortal):
    """Inherited class to add portal menu for warranty claims."""

    def _prepare_home_portal_values(self, counters):
        """Extend portal home values with warranty claim count."""
        values = super()._prepare_home_portal_values(counters)
        if isinstance(counters, list) and 'claim_count' in counters:
            user_partner_id = request.env.user.partner_id.id
            claim_count = request.env['warranty.claim'].search_count(
                [('customer_id', '=', user_partner_id)]
            )
            values['claim_count'] = claim_count
        return values

    @http.route('/my/claims', type='http', auth="user", website=True)
    def my_claims(self):
        """Render the portal user's warranty claims list page."""
        user_partner_id = request.env.user.partner_id.id
        claims = request.env['warranty.claim'].sudo().search(
            [('customer_id', '=', user_partner_id)]
        )
        claim_data = [
            {
                'customer_id': claim.customer_id.name,
                'product_id': claim.product_id.name,
                'sale_order_id': claim.sale_order_id.name,
                'status': claim.state,
            }
            for claim in claims
        ]
        return http.request.render(
            'product_warranty_management_odoo.portal_warranty_claims',
            {'claim_data': claim_data, 'page_name': 'claims'},
        )
