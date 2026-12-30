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
from odoo.tests import HttpCase, tagged

from odoo.addons.website_sale.tests.common import WebsiteSaleCommon


@tagged('post_install', '-at_install')
class TestWebsiteAddMultiProduct(WebsiteSaleCommon, HttpCase):
    """Test suite for server-side website_add_multiple_items_to_cart controller."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not getattr(cls, 'website', None):
            cls.website = cls.env.ref('base.default_website')

        cls.product_a = cls.env['product.product'].create({
            'name': 'Test Multi Product A',
            'sale_ok': True,
            'website_published': True,
            'list_price': 50.0,
        })
        cls.product_b = cls.env['product.product'].create({
            'name': 'Test Multi Product B',
            'sale_ok': True,
            'website_published': True,
            'list_price': 100.0,
        })
        cls.product_disallowed = cls.env['product.product'].create({
            'name': 'Test Disallowed Product',
            'sale_ok': False,
            'website_published': False,
            'list_price': 25.0,
        })

    def test_01_add_multiple_products_without_existing_cart(self):
        """Test adding products when visitor has no existing cart.

        Ensures creating a new cart from the current website works without
        AttributeError and correctly adds the selected items.
        """
        response = self.make_jsonrpc_request(
            '/shop/cart/add_multi_product',
            params={'product_ids': [self.product_a.id, self.product_b.id]},
        )

        self.assertEqual(response.get('added_qty'), 2)
        self.assertEqual(response.get('total_qty'), 2)
        self.assertEqual(response.get('failed_products'), [])

    def test_02_add_multiple_products_with_existing_cart(self):
        """Test adding products when a cart already exists with items."""
        # First request adds product A to establish cart
        res1 = self.make_jsonrpc_request(
            '/shop/cart/add_multi_product',
            params={'product_ids': [self.product_a.id]},
        )
        self.assertEqual(res1.get('added_qty'), 1)
        self.assertEqual(res1.get('total_qty'), 1)

        # Second request in the same session adds product A again and product B
        res2 = self.make_jsonrpc_request(
            '/shop/cart/add_multi_product',
            params={'product_ids': [self.product_a.id, self.product_b.id]},
        )
        self.assertEqual(res2.get('added_qty'), 2)
        self.assertEqual(res2.get('total_qty'), 3)
        self.assertEqual(res2.get('failed_products'), [])

    def test_03_handle_invalid_and_disallowed_products(self):
        """Test handling of invalid product IDs and disallowed products."""
        invalid_id = 99999999
        response = self.make_jsonrpc_request(
            '/shop/cart/add_multi_product',
            params={'product_ids': [self.product_a.id, self.product_disallowed.id, invalid_id]},
        )

        self.assertEqual(response.get('added_qty'), 1)
        self.assertIn(self.product_disallowed.id, response.get('failed_products', []))
        self.assertIn(invalid_id, response.get('failed_products', []))

    def test_04_add_empty_product_list(self):
        """Test calling the controller with an empty product list."""
        response = self.make_jsonrpc_request(
            '/shop/cart/add_multi_product',
            params={'product_ids': []},
        )

        self.assertEqual(response.get('added_qty'), 0)
        self.assertEqual(response.get('failed_products'), [])
