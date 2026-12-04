# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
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
################################################################################
from odoo.http import Controller, request, route


class FramelyCartDrawer(Controller):
    """Serve the content of the Framely cart drawer."""

    @route('/theme_framely/cart_drawer', type='jsonrpc', auth='public',
           website=True, sitemap=False)
    def cart_drawer(self):
        """Render the lines and totals of the current website cart.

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
                'theme_framely.cart_drawer_content', values),
            'cart_quantity': order_sudo.cart_quantity if order_sudo else 0,
        }
