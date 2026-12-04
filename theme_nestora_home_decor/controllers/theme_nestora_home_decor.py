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
from odoo.http import Controller, request, route


class NestoraStore(Controller):
    """Serve the drawers and the quick view of the Nestora theme.

    Only the presentation lives here: quantities, prices, taxes and the
    wishlist are the ones of the eCommerce records of the visitor.
    """

    @route('/theme_nestora_home_decor/cart_drawer', type='jsonrpc', auth='public',
           website=True, sitemap=False)
    def cart_drawer(self):
        """Render the lines and subtotal of the current website cart.

        :return: the drawer content and the number of items in the cart.
        :rtype: dict
        """
        order_sudo = request.cart
        values = {
            'website_sale_order': order_sudo,
            'checkout_href': '/shop/checkout?try_skip_step=true',
        }
        if order_sudo and order_sudo.website_order_line:
            step_values = request.env.website._get_checkout_step_values(
                '/shop/cart', order_sudo)
            values['checkout_href'] = step_values[
                'next_website_checkout_step_href']
        return {
            'html': request.env['ir.ui.view']._render_template(
                'theme_nestora_home_decor.cart_drawer_content', values),
            'cart_quantity': order_sudo.cart_quantity if order_sudo else 0,
        }

    @route('/theme_nestora_home_decor/wishlist_drawer', type='jsonrpc', auth='public',
           website=True, sitemap=False)
    def wishlist_drawer(self):
        """Render the products saved in the wishlist of the visitor.

        :return: the drawer content and the number of saved products.
        :rtype: dict
        """
        wishes = request.env['product.wishlist'].current()
        return {
            'html': request.env['ir.ui.view']._render_template(
                'theme_nestora_home_decor.wishlist_drawer_content', {'wishes': wishes}),
            'wish_count': len(wishes),
        }

    @route('/theme_nestora_home_decor/quick_view', type='jsonrpc', auth='public',
           website=True, sitemap=False)
    def quick_view(self, product_template_id):
        """Render the quick view of a product the visitor can access.

        :param int product_template_id: the product to show.
        :return: the quick view content, empty if the product is not available.
        :rtype: str
        """
        product = request.env['product.template'].search([
            ('id', '=', int(product_template_id)),
            *request.env.website.sale_product_domain(),
        ], limit=1)
        if not product:
            return ''
        return request.env['ir.ui.view']._render_template(
            'theme_nestora_home_decor.quick_view_content', {
                'product': product,
                'product_variant': product._create_first_product_variant(),
                'combination_info': product._get_combination_info(),
            })
