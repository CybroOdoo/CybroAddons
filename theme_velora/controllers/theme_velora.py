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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import logging

from odoo import http
from odoo.addons.http_routing.models.ir_http import slug
from odoo.http import request
from odoo.tools import formatLang

_logger = logging.getLogger(__name__)


class ThemeVeloraController(http.Controller):
    """ controller for the theme Velora to manage website pages"""

    _COLLECTION_CATEGORY_XMLIDS = {
        'men': 'theme_velora.public_category_men',
        'women': 'theme_velora.public_category_women',
        'unisex': 'theme_velora.public_category_unisex',
        'gift-sets': 'theme_velora.public_category_giftsets',
        'limited-editions': 'theme_velora.public_category_limited_editions',
    }

    @http.route('/ourstory', type="http", auth="public", website=True)
    def ourstory(self, **kw):
        """Method to render our website page ourstory."""
        return request.render("theme_velora.ourstory_page")

    @http.route('/collections', type="http", auth="public", website=True)
    def collections(self, **kw):
        """Method to render our website page collections."""
        return request.render("theme_velora.velora_collections", {
            'cat_men': request.env.ref('theme_velora.public_category_men', raise_if_not_found=False),
            'cat_women': request.env.ref('theme_velora.public_category_women', raise_if_not_found=False),
            'cat_unisex': request.env.ref('theme_velora.public_category_unisex', raise_if_not_found=False),
        })

    @http.route('/collections/<string:collection_key>', type='http',
                auth='public', website=True, sitemap=False)
    def collection_category(self, collection_key, **kw):
        """Redirect a stable collection URL to its current shop category URL.

        Snippet markup must remain static for the website editor.  Resolving
        the category here preserves category navigation without embedding
        QWeb expressions in removable snippet blocks.
        """
        category_xmlid = self._COLLECTION_CATEGORY_XMLIDS.get(collection_key)
        category = category_xmlid and request.env.ref(
            category_xmlid, raise_if_not_found=False)
        if not category:
            return request.redirect('/collections')
        # product.public.category carries no website_url field; website_sale
        # builds its own shop URLs this way (see its `category` controller).
        return request.redirect('/shop/category/%s' % slug(category))

    @http.route('/bestsellers', type="http", auth="public", website=True)
    def bestsellers_page(self, **kw):
        """Method to render our website page bestsellers."""
        return request.render("theme_velora.velora_bestsellers")

    @http.route('/velora/cart', type='http', auth='public', website=True,
                sitemap=False)
    def cart(self):
        """Method to render our website cart."""
        order = request.website.sale_get_order()

        return request.render(
            "theme_velora.velora_cart_drawer",
            {
                "order": order,
            }
        )

    @http.route("/velora/wishlist/ids", type="json", auth="public",
                website=True)
    def velora_wishlist_ids(self):
        """Return the current visitor's wishlist as product_id/wish_id pairs."""
        wishlist = request.env['product.wishlist'].current()
        return [{'product_id': w.product_id.id, 'wish_id': w.id} for w in
                wishlist]

    @http.route("/velora/wishlist/remove", type="json", auth="public",
                website=True)
    def velora_wishlist_remove(self, wish_id):
        """Remove a single item from the current visitor's wishlist.

        Only ever unlinks a record that is actually part of `.current()`'s
        result, so a visitor can never remove someone else's wishlist item
        by guessing an id.
        """
        wish = request.env['product.wishlist'].current().filtered(
            lambda w: w.id == int(wish_id)
        )
        wish.sudo().unlink()
        return True

    @http.route(
        "/velora/bestsellers",
        type="json",
        auth="public",
        website=True,
    )
    def bestsellers_data(self):
        """Return up to eight bestselling products for the home-page widget."""
        return self._serialize_bestsellers(
            self._get_bestseller_products(limit=8))

    def _get_bestseller_products(self, limit):
        """Return a sales-ranked, published product set for the current website."""
        lines = request.env["sale.order.line"].sudo().read_group(
            [
                ("state", "=", "sale"),
                ("product_id.website_published", "=", True),
                ("product_id.active", "=", True),
            ],
            ["product_id", "product_uom_qty:sum"],
            ["product_id"],
            orderby="product_uom_qty:sum DESC, product_id",
            limit=limit,
        )

        product_ids = [line["product_id"][0] for line in lines if
                       line.get("product_id")]
        products = request.env["product.product"].sudo().browse(product_ids)

        # A new shop has no confirmed sales yet.  Still show published products
        # rather than returning an empty home-page grid.
        if len(products) < limit:
            products += request.env["product.product"].sudo().search(
                [
                    ("website_published", "=", True),
                    ("active", "=", True),
                    ("id", "not in", product_ids),
                ],
                limit=limit - len(products),
            )
        return products

    def _serialize_bestsellers(self, products):
        """Serialize prices using the active website currency for both widgets."""
        currency = request.website.currency_id
        return [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description_sale or "",
                "price": p.lst_price,
                "price_display": formatLang(
                    request.env,
                    p.lst_price,
                    currency_obj=currency,
                ),
                "compare_price": getattr(p, "compare_list_price", 0),
                "rating": getattr(p, "rating_avg", 0.0) or 5.0,
                "review_count": getattr(p, "rating_count", 0) or 0,
                "url": p.website_url,
            }
            for p in products
        ]

    @http.route(
        "/velora/page-bestsellers",
        type="json",
        auth="public",
        website=True,
    )
    def page_bestsellers_data(self):
        """Return the first three products from the same ranked list as Home."""
        # Fetch the identical eight-item list used by the home widget first.
        # Applying a SQL LIMIT of three to grouped sales can pick a different
        # order for products tied on sold quantity.
        return self._serialize_bestsellers(
            self._get_bestseller_products(limit=8)[:3])

