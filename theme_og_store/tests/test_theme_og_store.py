# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

import json
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeOgStore(HttpCase):
    """Tests for Theme OG Store configuration, shop, and snippet routes."""

    def setUp(self):
        super().setUp()
        self.category = self.env['product.public.category'].create({
            'name': 'OG Test Category',
        })
        self.product = self.env['product.template'].create({
            'name': 'OG Test Product',
            'list_price': 99.0,
            'is_published': True,
            'sale_ok': True,
            'public_categ_ids': [(4, self.category.id)],
        })

    def test_01_og_configuration_model(self):
        """Test og.configuration creation and field values."""
        config = self.env['og.configuration'].create({
            'name': 'Test Config',
            'category_id': self.category.id,
            'best_products_ids': [(4, self.product.product_variant_id.id)],
        })
        self.assertEqual(config.name, 'Test Config')
        self.assertEqual(config.category_id, self.category)
        self.assertIn(self.product.product_variant_id, config.best_products_ids)

    def test_02_shop_page_renders(self):
        """Test /shop renders successfully with theme_og_store."""
        response = self.url_open('/shop')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'OG Test Product', response.content)

    def test_03_snippet_json_endpoints(self):
        """Test snippet and attribute JSON-RPC endpoints."""
        payload = json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}})
        headers = {'Content-Type': 'application/json'}
        for route in ('/get_best_sellers', '/get_exclusive_categories', '/get_product_categories'):
            res = self.url_open(route, data=payload, headers=headers)
            self.assertEqual(res.status_code, 200)
            body = json.loads(res.content)
            self.assertIn('result', body)

        attr_payload = json.dumps({
            'jsonrpc': '2.0',
            'method': 'call',
            'params': {'product_ids': [self.product.id]},
        })
        attr_res = self.url_open('/shop/products/attributes', data=attr_payload, headers=headers)
        self.assertEqual(attr_res.status_code, 200)
        attr_body = json.loads(attr_res.content)
        self.assertIn('result', attr_body)
