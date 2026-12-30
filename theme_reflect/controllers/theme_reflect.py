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
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.website_sale.controllers.wishlist import ProductWishlist
from odoo.http import request


class ReflectWebsiteSale(WebsiteSale):
    def _prepare_shop_payment_confirmation_values(self, order):
        values = super()._prepare_shop_payment_confirmation_values(order)
        values['hide_cart'] = True
        return values

    @http.route(
        ['/shop/new', '/shop/new/page/<int:page>'],
        type='http',
        auth='public',
        website=True,
        sitemap=WebsiteSale.sitemap_shop,
    )
    def shop_new(self, page=0):
        """ Controller to fetch the latest website product """
        website = request.env.website
        products = request.env['product.template'].with_context(website_id=website.id).search(
            [('is_published', '=', True), ('sale_ok', '=', True)],
            order='create_date desc, id desc',
            limit=15,
        )
        return request.render('theme_reflect.new_in_products_page', {
            'products': products,
            'website': website,
        })


class ReflectProductWishlist(ProductWishlist):
    @http.route('/shop/new/wishlist/remove', type='jsonrpc', auth='public', website=True)
    def shop_new_wishlist_remove(self, product_id, **kwargs):
        """ Wishlist remove from the new in page """
        wish = request.env['product.wishlist'].current().filtered(
            lambda w: w.product_id.id == int(product_id)
        )[:1]
        if wish:
            return self.remove_from_wishlist(wish.id)
        return True
