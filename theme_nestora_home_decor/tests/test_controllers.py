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
from odoo.tests import tagged

from odoo.addons.theme_nestora_home_decor.controllers.theme_nestora_home_decor import NestoraStore
from odoo.addons.website_sale.tests.common import MockRequest, WebsiteSaleCommon


@tagged('post_install', '-at_install')
class TestNestoraStore(WebsiteSaleCommon):
    """Test the drawers and the quick view routes of the theme."""

    @classmethod
    def setUpClass(cls):
        """Apply the theme on the website that serves the routes."""
        super().setUpClass()
        theme = cls.env['ir.module.module'].search(
            [('name', '=', 'theme_nestora_home_decor')], limit=1)
        theme._theme_load(cls.website)

    def test_cart_drawer_empty_cart(self):
        """The drawer of an empty cart shows no items."""
        with MockRequest(self.env, website=self.website):
            result = NestoraStore().cart_drawer()
        self.assertEqual(result['cart_quantity'], 0)
        self.assertTrue(result['html'])

    def test_cart_drawer_with_lines(self):
        """The drawer of a cart with lines gives its quantity."""
        with MockRequest(
                self.env, website=self.website, sale_order_id=self.cart.id):
            result = NestoraStore().cart_drawer()
        self.assertTrue(result['cart_quantity'])
        self.assertTrue(result['html'])

    def test_wishlist_drawer(self):
        """The wishlist drawer of a new visitor is empty."""
        with MockRequest(self.env, website=self.website):
            result = NestoraStore().wishlist_drawer()
        self.assertEqual(result['wish_count'], 0)
        self.assertTrue(result['html'])

    def test_quick_view(self):
        """A published product renders, an unknown one gives nothing."""
        template = self.product.product_tmpl_id
        template.sudo().website_published = True
        with MockRequest(self.env, website=self.website):
            controller = NestoraStore()
            self.assertTrue(controller.quick_view(template.id))
            self.assertEqual(controller.quick_view(0), '')
