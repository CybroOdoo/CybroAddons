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
from odoo.http import request


class WarrantyClaimController(http.Controller):
    """Class for Warranty claim controller."""

    @staticmethod
    def _parse_int(value):
        """Safely convert a route parameter to a positive integer or False."""
        try:
            parsed = int(value)
            return parsed if parsed > 0 else False
        except (TypeError, ValueError):
            return False

    @http.route('/warranty', type='http', auth="user", website=True)
    def warranty_claim(self):
        """Pass warranty claim details for authenticated user to the warranty claim page."""
        user = request.env.user
        if user.has_group('base.group_user'):
            customers = request.env['res.partner'].search([])
            sale_orders = request.env['sale.order'].search([
                ('is_warranty_check', '=', True),
            ])
            is_portal_user = False
        else:
            customers = user.partner_id
            sale_orders = request.env['sale.order'].search([
                ('partner_id', '=', user.partner_id.id),
                ('is_warranty_check', '=', True),
            ])
            is_portal_user = True

        products = request.env['product.template'].sudo().search([
            ('is_warranty_available', '=', True),
        ])
        return request.render('product_warranty_management_odoo.warranty_claim_page', {
            'sale_orders': sale_orders,
            'customers': customers,
            'products': products,
            'is_portal_user': is_portal_user,
        })

    @http.route('/warranty/claim/submit', type='http', auth="user", website=True)
    def warranty_claim_submit(self):
        """Render the warranty claim confirmation page."""
        return request.render('product_warranty_management_odoo.claim_thanks_view')

    @http.route('/partner/sale_order', type='json', auth="user", website=True)
    def get_sale_order_data(self, partner_id):
        """Get sale order data of selected customer (restricted to own orders for portal users)."""
        user = request.env.user
        if not user.has_group('base.group_user'):
            partner_id = user.partner_id.id
        else:
            partner_id = self._parse_int(partner_id)
        if not partner_id:
            return []
        return request.env['sale.order'].search_read(
            [('partner_id', '=', partner_id), ('is_warranty_check', '=', True)],
            fields=['id', 'name'],
        )

    @http.route('/partner/sale_order_line', type='json', auth="user", website=True)
    def get_sale_order_line_data(self, order_id):
        """Get sale order line data of selected order."""
        order_id = self._parse_int(order_id)
        if not order_id:
            return []
        user = request.env.user
        if not user.has_group('base.group_user'):
            order = request.env['sale.order'].search([
                ('id', '=', order_id),
                ('partner_id', '=', user.partner_id.id),
            ], limit=1)
            if not order:
                return []
        lines = request.env['sale.order.line'].sudo().search([
            ('order_id', '=', order_id),
            ('product_id.is_warranty_available', '=', True),
        ])
        return [
            {'id': line.id, 'product_id': [line.product_id.id, line.product_id.display_name]}
            for line in lines
        ]

    @http.route('/partner/warranty_claim_count', type='json', auth="user", website=True)
    def warranty_claim_count(self, sale_order_id):
        """Get claim count of selected sale order."""
        sale_order_id = self._parse_int(sale_order_id)
        if not sale_order_id:
            return 0
        user = request.env.user
        domain = [('sale_order_id', '=', sale_order_id)]
        if not user.has_group('base.group_user'):
            order = request.env['sale.order'].search([
                ('id', '=', sale_order_id),
                ('partner_id', '=', user.partner_id.id),
            ], limit=1)
            if not order:
                return 0
        return request.env['warranty.claim'].search_count(domain)

    @http.route('/read/sale_order', type='json', auth="user", website=True)
    def read_sale_order(self, order_id):
        """Read sale order warranty eligibility data."""
        order_id = self._parse_int(order_id)
        if not order_id:
            return []
        user = request.env.user
        domain = [('id', '=', order_id), ('is_warranty_check', '=', True)]
        if not user.has_group('base.group_user'):
            domain.append(('partner_id', '=', user.partner_id.id))
        return request.env['sale.order'].search(domain).read(['is_warranty_check'])

    @http.route('/check/selected_product', type='json', auth="user", website=True)
    def check_selected_product(self, product_id):
        """Check whether the selected product is a warranty product."""
        product_id = self._parse_int(product_id)
        if not product_id:
            return []
        return request.env['product.product'].sudo().search([
            ('id', '=', product_id),
            ('is_warranty_available', '=', True),
        ]).read(['is_warranty_available'])

    @http.route('/create_warranty_claim', type='json', auth="user", website=True)
    def create_warranty_claim(
        self, sale_order_id, customer_id=None, product_id=None,
        description=None, **kwargs
    ):
        """Create a warranty claim for the authenticated user and validate order ownership."""
        sale_order_id = self._parse_int(sale_order_id)
        product_id = self._parse_int(product_id)
        if not sale_order_id or not product_id:
            return False

        user = request.env.user
        if not user.has_group('base.group_user'):
            customer_id = user.partner_id.id
        else:
            customer_id = self._parse_int(customer_id) or user.partner_id.id

        # Validate that the sale order belongs to the customer and has warranty enabled
        order = request.env['sale.order'].sudo().search([
            ('id', '=', sale_order_id),
            ('partner_id', '=', customer_id),
            ('is_warranty_check', '=', True),
        ], limit=1)
        if not order:
            return False

        # Validate that product has active warranty in this order
        line = order.order_line.filtered(
            lambda l: l.product_id.id == product_id and l.product_id.is_warranty_available
        )
        if not line:
            return False

        claim = request.env['warranty.claim'].sudo().create({
            'customer_id': customer_id,
            'product_id': product_id,
            'sale_order_id': sale_order_id,
            'description': description or kwargs.get('additional_field') or '',
        })
        return bool(claim)
