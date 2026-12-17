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
import time

from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.variant import (
    WebsiteSaleVariantController,
)


class WebsiteClearCart(http.Controller):
    """Controller for website cart and customer rating operations."""

    @http.route(
        ['/shop/remove_items'],
        type='http',
        auth='public',
        website=True
    )
    def remove_cart_items(self, **kwargs):
        """Remove all items from the current website cart."""
        order = request.cart

        if order and order.exists():
            order.order_line.unlink()
            request.session['website_sale_cart_quantity'] = 0

        return request.redirect('/shop/cart')

    @http.route(
        '/final/customer_rating',
        type='http',
        auth='public',
        website=True,
        sitemap=False
    )
    def customer_order_rating(self, **kw):
        """Save customer feedback and rating for a sale order."""

        order_id_raw = kw.get('order_id')

        if not order_id_raw or not str(order_id_raw).strip().isdigit():
            return request.redirect('/shop')

        order = request.env['sale.order'].sudo().browse(
            int(order_id_raw)
        ).exists()

        if not order:
            return request.not_found()

        # Prevent writing arbitrary invalid rating values.
        # 'rating' is a selection field keyed '0'..'5'.
        try:
            rating = str(int(float(kw.get('rate_value') or 0)))
        except (ValueError, TypeError):
            return request.redirect('/shop')

        if rating not in dict(order._fields['rating'].selection):
            return request.redirect('/shop')

        order.write({
            'comment': kw.get('comment', ''),
            'rating': rating,
        })

        return request.redirect('/shop/confirmation')

    @http.route(
        '/get_dashboard_carousel',
        auth='public',
        type='jsonrpc',
    )
    def get_dashboard_carousel(self):
        """Return rendered Instagram carousel items."""

        events_per_slide = 3

        records = request.env['insta.post'].sudo().search(
            [],
            order='id desc'
        )

        records_grouped = [
            records[i:i + events_per_slide]
            for i in range(0, len(records), events_per_slide)
        ]

        values = {
            'objects': records_grouped,
            'events_per_slide': events_per_slide,
            'num_slides': len(records_grouped),
            'uniqueId': 'pc-%d' % int(time.time() * 1000),
        }

        return request.env['ir.ui.view']._render_template(
            'all_in_one_website_kit.s_carousel_template_items',
            values,
        )


class WebsiteSaleVariantControllerInherit(
    WebsiteSaleVariantController
):
    """Extend website variant combination information."""

    @http.route()
    def get_combination_info_website(
        self,
        product_template_id,
        product_id,
        combination,
        add_qty,
        uom_id=None,
        **kwargs
    ):
        """Include website_hide_variants in combination information."""

        res = super().get_combination_info_website(
            product_template_id,
            product_id,
            combination,
            add_qty,
            uom_id,
            **kwargs
        )

        if res.get('product_id'):
            product = request.env['product.product'].sudo().browse(
                res['product_id']
            ).exists()

            # A variant may have been deleted or become unavailable.
            res['website_hide_variants'] = (
                product.website_hide_variants if product else False
            )
        else:
            res['website_hide_variants'] = False

        return res
