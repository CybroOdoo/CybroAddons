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
from odoo import http
from odoo.http import request


class TopSellingProducts(http.Controller):
    """Controller that provides the data for the top-selling products
    snippet."""

    @http.route('/top_products/categories', type='jsonrpc', auth='public',
                website=True)
    def products_categories(self):
        """Return top sold products, their unique categories, and the current website."""
        current_website = request.env.website.id
        products = request.env['product.template'].with_user(
            request.env.ref('base.user_admin')).search_read(
            [('is_published', '=', True)],
            fields=['name', 'public_categ_ids', 'website_id', 'sales_count'],
        )
        products = [p for p in products if p.get('sales_count', 0) >= 1]

        category_ids = {cat_id for prod in products for cat_id in
                        prod['public_categ_ids']}
        unique_categories = request.env[
            'product.public.category'].sudo().search_read(
            [('id', 'in', list(category_ids))],
            fields=['name', 'website_id'],
        )
        return products, unique_categories, current_website
