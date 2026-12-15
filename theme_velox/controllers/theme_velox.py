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
#    This program is distributed in the hope that it will be useful,`
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################

"""Website collection pages for the Velox Sports Theme."""

# pylint: disable=import-error,no-name-in-module,protected-access
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import TableCompute, WebsiteSale
from odoo.tools import lazy


class VeloxWebsiteSale(WebsiteSale):
    """Controller extension for Velox Sports Theme."""

    # pylint: disable=too-few-public-methods

    def _velox_build_filtered_response(self, result, filtered_products, url, page, post):  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        """
        Build a filtered response for the shop collection pages.

        :param result: The original response from the shop method.
        :param filtered_products: The filtered list of product templates.
        :param url: The base URL for the collection.
        :param page: The current page number.
        :param post: Additional POST or GET parameters.
        :return: Updated response with filtered products and pagination.
        """
        if not result.qcontext:
            return result
        product_count = len(filtered_products)
        ppg = result.qcontext.get('ppg') or 21
        ppr = result.qcontext.get('ppr') or 4
        website = request.env.website
        keep = result.qcontext.get('keep')
        pager_args = dict(keep.args if keep else {}, **post)
        pager = website.pager(
            url=url, total=product_count, page=page, step=ppg, url_args=pager_args
        )
        offset = pager['offset']
        products = filtered_products[offset:offset + ppg]
        # Keep the same product and pricing context as Odoo 20's shop controller.
        variant_ids = [product._get_first_possible_variant_id() for product in products]
        variants = request.env['product.product'].sudo().browse(vid for vid in variant_ids if vid)
        variants.fetch()
        variants_by_id = {variant.id: variant for variant in variants}
        product_variants = {
            product: variants_by_id.get(variant_id, request.env['product.product'])
            for product, variant_id in zip(products, variant_ids)
        }
        products_prices = products._get_sales_prices(
            request.pricelist.with_context(**request.env.context),
            request.fiscal_position.with_context(**request.env.context),
            website.with_context(**request.env.context),
        )
        grouped_values = request.env['product.attribute.value']._read_group(
            domain=[
                ('pav_attribute_line_ids.product_tmpl_id', 'in', filtered_products.ids),
                ('attribute_id.visibility', '=', 'visible'),
            ],
            groupby=['attribute_id'],
            aggregates=['id:recordset'],
            order='attribute_id',
        )
        values_by_attribute = {
            attribute: values.sorted() for attribute, values in grouped_values
        }
        product_query_params = result.qcontext.get('product_query_params', {})

        result.qcontext.update({
            'search_product': filtered_products,
            'search_count': product_count,
            'pager': pager,
            'products': products,
            'product_variants': product_variants,
            'get_product_prices': lambda product: products_prices[product.id],
            'bins': lazy(lambda: TableCompute().process(products, ppg, ppr)),
            'attributes': request.env['product.attribute'].union(values_by_attribute.keys()),
            'pavs_per_attribute': values_by_attribute,
            'previewed_attribute_values': lazy(
                lambda: products._get_previewed_attribute_values(product_query_params)
            ),
        })
        result.qcontext['shop_path'] = url
        if result.qcontext.get('keep'):
            result.qcontext['keep'].path = url
        return result

    @http.route([
        '/shop/sale', '/shop/sale/page/<int:page>',
        '/shop/new-release', '/shop/new-release/page/<int:page>',
        '/shop/trending', '/shop/trending/page/<int:page>'
    ], type='http', auth='public', website=True)
    def shop_collection(
        self, page=0, category=None, search='', min_price=0.0,
        max_price=0.0, tags='', on_sale=None, in_stock=None, **post
    ):  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        """
        Serve custom shop collections (Sale, New Release, Trending).

        :param page: Page number for pagination.
        :param category: Optional product category.
        :param search: Search string.
        :param min_price: Minimum price filter.
        :param max_price: Maximum price filter.
        :param tags: Product tag filter.
        :param on_sale: Whether to show discounted products only.
        :param in_stock: Whether to show in-stock products only.
        :param post: Additional POST or GET parameters.
        :return: Rendered response of the shop page with filtered collection.
        """
        path = request.httprequest.path
        collection = 'sale'
        if 'new-release' in path:
            collection = 'new-release'
        elif 'trending' in path:
            collection = 'trending'

        # The collection route reuses the standard shop response before filtering it.
        result = self.shop(
            page=page,
            category=category,
            search=search,
            min_price=min_price,
            max_price=max_price,
            tags=tags,
            on_sale=on_sale,
            in_stock=in_stock,
            **post,
        )
        if not getattr(result, 'qcontext', None):
            return result
        all_published = result.qcontext.get('search_product')
        if all_published is None:
            return result

        filtered = all_published
        if collection == 'sale':
            sale_ribbon = request.env.ref(
                'website_sale.sale_ribbon', raise_if_not_found=False
            )
            if sale_ribbon:
                filtered = all_published.filtered(
                    lambda p: p.website_ribbon_id.id == sale_ribbon.id
                )
            else:
                filtered = all_published.filtered(lambda p: p.website_ribbon_id)
        elif collection == 'new-release':
            new_ribbon = request.env.ref(
                'website_sale.new_ribbon', raise_if_not_found=False
            )
            if new_ribbon:
                filtered = all_published.filtered(
                    lambda p: p.website_ribbon_id.id == new_ribbon.id
                )
            else:
                filtered = all_published.filtered(
                    lambda p: (
                        p.website_ribbon_id
                        and 'new' in (p.website_ribbon_id.html or '').lower()
                    )
                )
        elif collection == 'trending':
            trending_ids = request.env.website._velox_trending_template_ids(limit=500)
            if trending_ids:
                id_set = set(all_published.ids)
                ordered_ids = [tid for tid in trending_ids if tid in id_set]
                filtered = all_published.browse(ordered_ids)
            else:
                filtered = all_published.sorted(key=lambda p: p.create_date, reverse=True)

        return self._velox_build_filtered_response(
            result, filtered, f'/shop/{collection}', page, post
        )
