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
from odoo.tests import tagged

from odoo.addons.theme_framely.controllers.theme_framely import FramelyCartDrawer
from odoo.addons.website_sale.tests.common import MockRequest, WebsiteSaleCommon


@tagged('post_install', '-at_install')
class TestFramelyCartDrawer(WebsiteSaleCommon):
    """Test the Framely slide-out cart drawer controller."""

    @classmethod
    def setUpClass(cls):
        """Apply Theme Framely on the test website."""
        super().setUpClass()
        theme = cls.env['ir.module.module'].search(
            [('name', '=', 'theme_framely')], limit=1)
        theme._theme_load(cls.website)

    def test_cart_drawer_empty_cart(self):
        """An empty cart returns zero items and rendered empty-state HTML."""
        with MockRequest(self.env, website=self.website):
            result = FramelyCartDrawer().cart_drawer()
        self.assertEqual(result['cart_quantity'], 0)
        self.assertIn('Your bag is empty', result['html'])

    def test_cart_drawer_with_lines(self):
        """A cart with order lines returns its quantity and brand markup."""
        self.product.product_tmpl_id.sudo().brand_name = 'Framely Atelier'
        with MockRequest(
                self.env, website=self.website, sale_order_id=self.cart.id):
            result = FramelyCartDrawer().cart_drawer()
        self.assertTrue(result['cart_quantity'])
        self.assertIn('Framely Atelier', result['html'])

