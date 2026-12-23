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
from odoo.http.session import touch
from odoo.tools import plaintext2html
from odoo.addons.website_sale.controllers.cart import Cart
from odoo.addons.website_sale.controllers.main import WebsiteSale


class KidsCareController(http.Controller):
    """
    Controller for the Kids Care theme.
    Handles redirection for specific shop categories and provides a robust
    cart update mechanism.
    """

    @http.route('/sitemap', type='http', auth='public', website=True, sitemap=True)
    def sitemap_page(self, **kw):
        """Render a human-readable HTML Site Map page."""
        website = request.env.website
        categories = request.env['product.public.category'].sudo().search(
            website.website_domain(), order='sequence, name'
        )
        blogs = request.env['blog.blog'].sudo().search(
            website.website_domain(), order='name'
        )
        return request.render('theme_kids_care.sitemap_page', {
            'categories': categories,
            'blogs': blogs,
        })

    @http.route('/shop/baby_tshirt', type='http', auth="public", website=True)
    def baby_tshirt_redirect(self, **post):
        """ Redirects the user to the 'BABY T-SHIRT' category page. """
        category = request.env.ref('theme_kids_care.public_category_baby_tshirt', raise_if_not_found=False)
        if not category:
            category = request.env['product.public.category'].sudo().search([('name', '=', 'BABY T-SHIRT')], limit=1)
        if category:
            return request.redirect('/shop/category/%s' % request.env['ir.http']._slug(category))
        return request.redirect('/shop')

    @http.route('/shop/baby_feeding', type='http', auth="public", website=True)
    def baby_feeding_redirect(self, **post):
        """ Redirects the user to the 'BABY FEEDING' category page. """
        category = request.env.ref('theme_kids_care.public_category_baby_feeding', raise_if_not_found=False)
        if not category:
            category = request.env['product.public.category'].sudo().search([('name', '=', 'BABY FEEDING')], limit=1)
        if category:
            return request.redirect('/shop/category/%s' % request.env['ir.http']._slug(category))
        return request.redirect('/shop')

    @http.route('/shop/baby_toys', type='http', auth="public", website=True)
    def baby_toys_redirect(self, **post):
        """ Redirects the user to the 'BABY TOYS' category page. """
        category = request.env.ref('theme_kids_care.public_category_baby_toys', raise_if_not_found=False)
        if not category:
            category = request.env['product.public.category'].sudo().search([('name', '=', 'BABY TOYS')], limit=1)
        if category:
            return request.redirect('/shop/category/%s' % request.env['ir.http']._slug(category))
        return request.redirect('/shop')

    @http.route('/shop/cart/update/http', type='http', auth='public',
                methods=['POST'], website=True, sitemap=False)
    def cart_update_http(self, product_id, add_qty=1, **kw):
        """Submit theme forms through the native cart validation and pricing logic."""
        product = request.env['product.product'].browse(int(product_id)).exists()
        if not product:
            return request.redirect('/shop')
        Cart().add_to_cart(
            product_template_id=product.product_tmpl_id.id,
            product_id=product.id,
            quantity=float(add_qty),
        )
        return request.redirect('/shop/cart')

    @http.route('/theme_kids_care/order-comment', type='jsonrpc', auth='public',
                methods=['POST'], website=True)
    def save_order_comment(self, comment=''):
        order = request.cart
        if not order or order.state != 'draft':
            return {'saved': False}
        comment = str(comment).strip()[:5000]
        draft = request.session.get('kids_care_order_comment') or {}
        previous = draft.get('comment', '') if draft.get('order_id') == order.id else ''
        if comment != previous:
            if comment:
                order._message_log(body=plaintext2html(comment))
            request.session['kids_care_order_comment'] = {'order_id': order.id, 'comment': comment}
        return {'saved': True}

    @http.route('/shop/wishlist/toggle', type='jsonrpc', auth="public", website=True)
    def toggle_wishlist(self, product_id, **kw):
        """ Toggle wishlist for a given product_id. """
        product_id = int(product_id)
        Wishlist = request.env['product.wishlist']
        if request.env.website.is_public_user():
            Wishlist = Wishlist.sudo()
            partner_id = False
        else:
            partner_id = request.env.user.partner_id.id

        # Check if the product is already in the wishlist
        existing_wish = Wishlist.current().filtered(lambda w: w.product_id.id == product_id)
        if existing_wish:
            # Remove it
            wish_id = existing_wish[0].id
            if not partner_id:
                wish_ids = request.session.get('wishlist_ids') or []
                if wish_id in wish_ids:
                    request.session['wishlist_ids'].remove(wish_id)
                    touch(request.session)
            existing_wish.unlink()
            return {'action': 'removed', 'product_ids': Wishlist.current().product_id.ids}
        else:
            # Add it
            product = request.env['product.product'].browse(product_id)
            price = product._get_combination_info_variant()['price']
            wish = Wishlist._add_to_wishlist(
                request.pricelist.id,
                request.env.website.currency_id.id,
                request.env.website.id,
                price,
                product_id,
                partner_id
            )
            if not partner_id:
                request.session['wishlist_ids'] = request.session.get('wishlist_ids', []) + [wish.id]
            return {'action': 'added', 'product_ids': Wishlist.current().product_id.ids}


class KidsCareWebsiteSale(WebsiteSale):

    KIDS_PAGE_SIZES = (12, 24, 48, 96)

    @http.route()
    def shop(self, *args, **post):
        """Support the "Show" selector: `?ppg=<n>` sets the page size for this request only."""
        try:
            ppg = int(post.get('ppg') or 0)
        except (TypeError, ValueError):
            ppg = 0
        website = self.env.website
        if ppg not in self.KIDS_PAGE_SIZES or not website:
            return super().shop(*args, **post)
        field = website._fields['shop_ppg']
        original = website.shop_ppg
        # Override the value in the cache only (not dirty): nothing is written to the database.
        website.env.cache.set(website, field, ppg)
        try:
            return super().shop(*args, **post)
        finally:
            website.env.cache.set(website, field, original)

    def _get_additional_shop_values(self, values, **kwargs):
        result = super()._get_additional_shop_values(values, **kwargs)
        result['kids_special_offers'] = request.httprequest.path.startswith('/special-offers')
        return result

    @http.route(['/special-offers', '/special-offers/page/<int:page>'],
                type='http', auth='public', website=True, sitemap=True)
    def special_offers(self, page=0, **post):
        post.pop('on_sale', None)
        response = self.shop(page=page, on_sale='1', **post)
        if getattr(response, 'qcontext', None):
            response.qcontext['kids_special_offers'] = True
            pager = response.qcontext.get('pager', {})
            for item in [pager.get('page', {}), pager.get('page_first', {}),
                         pager.get('page_last', {}), pager.get('page_previous', {}),
                         pager.get('page_next', {}), *pager.get('pages', [])]:
                if item.get('url'):
                    item['url'] = item['url'].replace('/shop', '/special-offers', 1)
        return response

    def _shop_lookup_products(self, options, post, search, website):
        fuzzy_search_term, product_count, search_result = super()._shop_lookup_products(options, post, search, website)

        if request.httprequest.path.startswith('/special-offers'):
            prices = search_result._get_sales_prices(
                request.pricelist, request.fiscal_position, website,
            )
            search_result = search_result.filtered(
                lambda product: prices[product.id].get('base_price', 0)
                > prices[product.id]['price_reduce']
            )
            product_count = len(search_result)

        # Sort wishlist items first
        if 'product.wishlist' in request.env:
            wish_tmpl_ids = set(request.env['product.wishlist'].current().product_id.product_tmpl_id.ids)
            if wish_tmpl_ids:
                # Separate wishlist products and others
                wish_products = search_result.filtered(lambda p: p.id in wish_tmpl_ids)
                other_products = search_result.filtered(lambda p: p.id not in wish_tmpl_ids)
                # Re-concat them: wish products first, then others
                search_result = wish_products + other_products

        return fuzzy_search_term, product_count, search_result
