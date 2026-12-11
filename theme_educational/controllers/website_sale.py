# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
from odoo.addons.website_sale.controllers.main import WebsiteSale


class MyWebsiteSale(WebsiteSale):

    RECENTLY_VIEWED_KEY = 'recently_viewed_products'
    RECENTLY_VIEWED_LIMIT = 3

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_recently_viewed_product_ids(self):
        """Return the recently viewed product template ids of the session."""
        return request.session.get(self.RECENTLY_VIEWED_KEY, [])

    def _update_recently_viewed_products(self, product_id):
        """Add a product to the session, keeping only the latest ones."""
        recently_viewed = [
            pid for pid in self._get_recently_viewed_product_ids() if pid != product_id
        ]
        recently_viewed.append(product_id)
        request.session[self.RECENTLY_VIEWED_KEY] = recently_viewed[-self.RECENTLY_VIEWED_LIMIT:]

    @staticmethod
    def _get_selected_category_ids():
        """Category ids ticked in the shop sidebar (``category_ids[]``)."""
        return [
            int(value)
            for value in request.httprequest.args.getlist('category_ids[]')
            if value.isdigit()
        ]

    @staticmethod
    def _is_recent_filter():
        return request.httprequest.args.get('recent') == '1'

    # ------------------------------------------------------------------
    # Shop hooks
    # ------------------------------------------------------------------
    def _shop_lookup_products(self, options, post, search, website):
        """Apply the sidebar filters on top of the standard search result.

        The standard method returns the full result set (sorted, un-paginated)
        and the shop route paginates it afterwards, so filtering here keeps the
        sort order, the product count and the pager correct.
        """
        fuzzy_search_term, product_count, products = super()._shop_lookup_products(
            options, post, search, website,
        )
        category_ids = self._get_selected_category_ids()
        if category_ids:
            products = products.filtered_domain([('public_categ_ids', 'in', category_ids)])
        if self._is_recent_filter():
            products = products.filtered_domain(
                [('id', 'in', self._get_recently_viewed_product_ids())]
            )
        return fuzzy_search_term, len(products), products

    def _get_additional_shop_values(self, values, **post):
        """Inject the category list and the recent filter state in the shop."""
        values = super()._get_additional_shop_values(values, **post)
        recent_ids = self._get_recently_viewed_product_ids()
        values.update({
            'is_recent_filter': self._is_recent_filter(),
            'selected_category_ids_all': self._get_selected_category_ids(),
            'all_categories': request.env['product.public.category'].search(
                request.env.website.website_domain(), order='name asc',
            ),
            'recently_viewed_products': request.env['product.template'].browse(recent_ids).exists(),
            'has_recently_viewed': bool(recent_ids),
        })
        return values

    @http.route()
    def product(self, product, category='', search='', **kwargs):
        """Remember the viewed product before rendering the product page."""
        self._update_recently_viewed_products(product.id)
        return super().product(product=product, category=category, search=search, **kwargs)
