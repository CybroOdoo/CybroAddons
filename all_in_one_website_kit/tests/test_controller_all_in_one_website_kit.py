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
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.website_sale.controllers.variant import (
    WebsiteSaleVariantController,
)

from ..controllers.all_in_one_website_kit import (
    WebsiteSaleVariantControllerInherit,
)


@tagged('post_install', '-at_install')
class TestWebsiteClearCartController(HttpCase):
    """Test cases for WebsiteClearCart controller."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Clear Cart Customer',
            'email': 'clearcart@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test Clear Cart Product',
            'list_price': 25.0,
            'website_published': True,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 2.0,
                    'price_unit': 25.0,
                })
            ]
        })

    def test_remove_cart_items_redirect(self):
        """Test /shop/remove_items route redirects to /shop/cart."""
        response = self.url_open('/shop/remove_items', allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/shop/cart'))

    def test_customer_order_rating_valid(self):
        """Test /final/customer_rating route with valid order_id."""
        url = f'/final/customer_rating?order_id={self.sale_order.id}&comment=Superb+service&rate_value=5'
        response = self.url_open(url, allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/shop/confirmation'))

        order = self.env['sale.order'].browse(self.sale_order.id)
        self.assertEqual(order.comment, 'Superb service')
        self.assertEqual(order.rating, '5')

    def test_customer_order_rating_invalid(self):
        """Test /final/customer_rating route with invalid order_id redirects to /shop."""
        response = self.url_open('/final/customer_rating?order_id=invalid', allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/shop'))

        response_empty = self.url_open('/final/customer_rating?order_id=', allow_redirects=False)
        self.assertIn(response_empty.status_code, (302, 303))
        self.assertTrue(response_empty.headers.get('Location', '').endswith('/shop'))

    def test_get_dashboard_carousel(self):
        """Test /get_dashboard_carousel returns rendered carousel items."""
        self.env['insta.post'].create({
            'name': 'post_carousel_1',
            'caption': 'Carousel Post 1',
        })
        result = self.make_jsonrpc_request('/get_dashboard_carousel')
        self.assertIsInstance(result, str)
        self.assertIn('Follow Us On Instagram', result)
        self.assertIn('carousel-inner', result)

    def test_get_combination_info_website_hide_variants(self):
        """Test /website_sale/get_combination_info includes website_hide_variants."""
        self.product.website_hide_variants = True
        result = self.make_jsonrpc_request('/website_sale/get_combination_info', {
            'product_template_id': self.product.product_tmpl_id.id,
            'product_id': self.product.id,
            'combination': [],
            'add_qty': 1,
        })
        self.assertIsInstance(result, dict)
        self.assertIn('website_hide_variants', result)
        self.assertTrue(result['website_hide_variants'])

        self.product.website_hide_variants = False
        result_unhide = self.make_jsonrpc_request('/website_sale/get_combination_info', {
            'product_template_id': self.product.product_tmpl_id.id,
            'product_id': self.product.id,
            'combination': [],
            'add_qty': 1,
        })
        self.assertFalse(result_unhide['website_hide_variants'])

    def test_remove_cart_items_with_cart(self):
        """/shop/remove_items empties a cart that has lines."""
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.product.product_tmpl_id.id,
            'product_id': self.product.id,
            'quantity': 2,
        })
        cart = self.env['sale.order'].search([
            ('order_line.product_id', '=', self.product.id),
            ('website_id', '!=', False),
        ], order='id desc', limit=1)
        self.assertTrue(cart.order_line)

        response = self.url_open('/shop/remove_items', allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        cart.invalidate_recordset()
        self.assertFalse(cart.order_line)

    def test_customer_order_rating_nonexistent_order(self):
        """A numeric but unknown order id returns 404."""
        response = self.url_open('/final/customer_rating?order_id=99999999')
        self.assertEqual(response.status_code, 404)

    def test_customer_order_rating_invalid_rate_value(self):
        """Non-numeric or out-of-range ratings redirect to /shop."""
        for rate in ('abc', '9', '-1'):
            response = self.url_open(
                f'/final/customer_rating?order_id={self.sale_order.id}'
                f'&rate_value={rate}', allow_redirects=False)
            self.assertIn(response.status_code, (302, 303))
            self.assertTrue(
                response.headers.get('Location', '').endswith('/shop'))
        self.assertFalse(self.sale_order.rating)

    def test_get_combination_info_without_product(self):
        """website_hide_variants is False when no variant matches."""
        controller = WebsiteSaleVariantControllerInherit()
        with MockRequest(self.env), patch.object(
                WebsiteSaleVariantController, 'get_combination_info_website',
                return_value={'product_id': False}):
            res = controller.get_combination_info_website(
                self.product.product_tmpl_id.id, False, [], 1)
        self.assertFalse(res['website_hide_variants'])
