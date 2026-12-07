# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from collections import defaultdict
from datetime import timedelta

from odoo import fields, http
from odoo.http import request


class WebsiteProduct(http.Controller):
    """Read-only product snippets restricted to the current website."""

    def _product_values(self, products):
        rating = request.env.website.is_view_active('website_sale.product_comment')
        values = []
        for product in products:
            if product._name == 'product.product':
                combination = product._get_combination_info_variant()
            else:
                combination = product._get_combination_info()
            values.append({
                **combination,
                'id': product.id,
                'website_url': product.website_url,
                # Odoo 20 restricts rating fields; expose only the public average
                # after the product has passed the website visibility rules.
                'ratings': round(product.sudo().rating_avg, 2) if rating else 0,
                'rating': rating,
            })
        return values

    def _render_products(self, template, key, products):
        return request.env['ir.ui.view']._render_template(
            template, {key: self._product_values(products)}
        )

    def _ranked_products(self, groups, limit):
        # Combine variant statistics before ranking product templates.
        totals = defaultdict(float)
        for variant, quantity in groups:
            totals[variant.product_tmpl_id.id] += quantity
        products = request.env['product.template'].search([
            *request.env.website.sale_product_domain(),
            ('is_published', '=', True),
            ('id', 'in', list(totals)),
        ])
        return products.sorted(lambda product: (-totals[product.id], product.id))[:limit]

    @http.route('/get_featured_product', auth='public', type='jsonrpc',
                website=True, readonly=True)
    def get_featured_products(self):
        configuration = request.env.ref('theme_silon.silon_configuration_data')
        # Only the configuration needs elevated access; products retain public rules.
        configured_ids = configuration.sudo().featured_product_ids.ids
        products = request.env['product.product'].search([
            *request.env.website.sale_product_domain(),
            ('is_published', '=', True),
            ('id', 'in', configured_ids),
        ])
        return self._render_products(
            'theme_silon.featured_product_snippet', 'products', products
        )

    @http.route('/get_popular_product', auth='public', type='jsonrpc',
                website=True, readonly=True)
    def get_popular_products(self):
        now = fields.Datetime.now()
        groups = request.env['sale.order.line'].sudo()._read_group([
            ('order_id.date_order', '>=', now - timedelta(days=7)),
            ('order_id.date_order', '<=', now),
            ('order_id.website_id', '=', request.env.website.id),
            ('order_id.state', '=', 'sale'),
            ('display_type', '=', False),
            ('product_id', '!=', False),
        ], ['product_id'], ['product_uom_qty:sum'])
        products = self._ranked_products(groups, 4)
        return self._render_products(
            'theme_silon.popular_snippet', 'website_product_ids', products
        )

    @http.route('/get_trending_product', auth='public', type='jsonrpc',
                website=True, readonly=True)
    def get_trending_product(self):
        now = fields.Datetime.now()
        groups = request.env['website.track'].sudo()._read_group([
            ('visit_datetime', '>=', now - timedelta(days=7)),
            ('visit_datetime', '<=', now),
            ('visitor_id.website_id', '=', request.env.website.id),
            ('product_id', '!=', False),
        ], ['product_id'], ['__count'])
        products = self._ranked_products(groups, 8)
        return self._render_products(
            'theme_silon.trending_snippet', 'product_ids', products
        )
