# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Public website routes for Bake House pages and custom orders."""

import logging

# pylint: disable=import-error
from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.tools.misc import format_amount
from werkzeug.exceptions import BadRequest

_logger = logging.getLogger(__name__)

WEBSITE_ORDER_FIELDS = {
    'occasion', 'type', 'order_type', 'date', 'pickup_date', 'time',
    'pickup_time', 'quantity', 'qty', 'description', 'items_description',
    'message', 'dietary_notes', 'notes', 'contact_name', 'name',
    'partner_name', 'email', 'email_from', 'partner_email', 'phone',
    'partner_phone',
}


def create_order_and_lead(env, values):
    """Create a bakehouse order and its linked CRM lead.

    The lead is created by ``bakehouse.order.create_order_from_website``;
    this helper only keeps the elevated call in one place for the route
    and the tests.
    """
    return env['bakehouse.order'].sudo().create_order_from_website(values)


class BakehouseOrderController(http.Controller):
    """Serve product lookups and accept bakery order enquiries."""

    @http.route(
        ['/bakehouse/product-info'], type='jsonrpc', auth='public',
        website=True, methods=['POST'],
    )
    def product_info(self, product_id=None, **_kwargs):
        """Return the name of a published menu product for order form prefill."""
        try:
            product = request.env['product.template'].sudo().search([
                ('id', '=', int(product_id)),
                ('website_published', '=', True),
                ('sale_ok', '=', True),
                ('website_id', 'in', [False, request.website.id]),
            ], limit=1)
        except (TypeError, ValueError):
            product = request.env['product.template']
        return {'name': product.name} if product else {'name': False}

    @http.route(
        ['/bakehouse/featured-products'], type='jsonrpc', auth='public',
        website=True, methods=['POST'],
    )
    def featured_products(self, **_kwargs):
        """Return up to 4 published featured products for the home page grid."""
        products = request.env['product.template'].sudo().search([
            ('website_published', '=', True),
            ('sale_ok', '=', True),
            ('website_id', 'in', [False, request.website.id]),
        ], limit=4, order='website_sequence asc, id asc')
        currency = request.website.currency_id
        return {
            'products': [
                {
                    'id': prod.id,
                    'name': prod.name,
                    'url': prod.website_url,
                    'image_url': (
                        f'/web/image/product.template/{prod.id}/image_1024'
                        if prod.image_1024
                        else '/theme_bakehouse/static/image_content/product-croissants.jpg'
                    ),
                    'price': format_amount(request.env, prod.list_price, currency),
                    'description': prod.description_sale or '',
                    'categories': prod.public_categ_ids.mapped('name'),
                }
                for prod in products
            ],
        }

    @http.route(['/contact'], type='http', auth='public', website=True)
    def contact_alias(self, **_kw):
        """Redirect skeleton contact route to Odoo contactus."""
        return request.redirect('/contactus')

    @http.route(['/story'], type='http', auth='public', website=True)
    def story_alias(self, **_kw):
        """Redirect skeleton story route to our-story."""
        return request.redirect('/our-story')

    @http.route(
        ['/bakehouse/order/submit'], type='jsonrpc', auth='public',
        website=True, methods=['POST'],
    )
    def submit_order(self, **post):
        """Create the bakery order and a CRM lead from the website form."""
        csrf_token = post.pop('csrf_token', None)
        if not request.validate_csrf(csrf_token):
            raise BadRequest("Invalid CSRF token")

        unexpected_fields = set(post) - WEBSITE_ORDER_FIELDS
        if unexpected_fields:
            return {
                'status': 'error',
                'message': 'The submitted order contains unsupported fields.',
            }

        # Keep the elevated model operation limited to fields consumed by the
        # website order validator; never pass the raw JSON-RPC payload onward.
        values = {field: post[field] for field in WEBSITE_ORDER_FIELDS if field in post}
        try:
            with request.env.cr.savepoint():
                result = create_order_and_lead(request.env, values)
            return result
        except (AccessError, UserError, TypeError, ValueError) as error:
            _logger.exception("Error submitting Bake House order: %s", error)
            return {
                'status': 'error',
                'message': str(error) or 'Please review your order and try again.',
            }
