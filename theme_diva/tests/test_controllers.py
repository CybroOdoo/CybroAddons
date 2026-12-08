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

from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install', 'theme_diva')
class TestDivaControllers(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.template'].create({
            'name': 'Diva Ctrl Product', 'is_published': True,
            'is_popular': True, 'list_price': 25.0})
        cls.featured = cls.env.ref('theme_diva.featured_product')
        cls.featured.featured_list_ids.unlink()
        cls.env['product.featured.relation'].create({
            'product_id': cls.product.id,
            'featured_rel_id': cls.featured.id})
        cls.blog = cls.env['blog.blog'].create({'name': 'Diva Blog'})
        now = fields.Datetime.now()
        cls.post_ok = cls.env['blog.post'].create({
            'name': 'Diva Past Post', 'blog_id': cls.blog.id,
            'is_published': True,
            'published_date': now - timedelta(days=1)})
        cls.post_future = cls.env['blog.post'].create({
            'name': 'Diva Future Post', 'blog_id': cls.blog.id,
            'is_published': True,
            'published_date': now + timedelta(days=5)})

    # ---- /popular/products
    def test_popular_products(self):
        data = self.make_jsonrpc_request('/popular/products', {})
        match = [p for p in data if p['id'] == self.product.id]
        self.assertEqual(len(match), 1)
        self.assertEqual(match[0]['name'], 'Diva Ctrl Product')
        self.assertEqual(match[0]['variant_count'], 1)
        self.assertEqual(
            match[0]['image_url'],
            f'/web/image/product.template/{self.product.id}/image_1920')

    # ---- blog
    def test_get_blog_post(self):
        posts = self.make_jsonrpc_request('/get_blog_post', {})['posts_recent']
        names = [p['name'] for p in posts]
        self.assertIn('Diva Past Post', names)
        self.assertNotIn('Diva Future Post', names)
        self.assertLessEqual(len(posts), 3)

    def test_get_blog_posts(self):
        posts = self.make_jsonrpc_request('/get_blog_posts', {})['posts_recent']
        self.assertIn('Diva Past Post', [p['name'] for p in posts])
        self.assertLessEqual(len(posts), 4)

    # ---- featured
    def test_get_featured_product(self):
        res = self.make_jsonrpc_request('/get_featured_product', {})
        items = res['featured_products1']
        self.assertEqual([i['product'] for i in items], [self.product.id])
        self.assertEqual(items[0]['list_price'], 25.0)
        self.assertIn('rating_count', items[0])
        self.assertIn('website_url', items[0])

    def test_get_featured_products(self):
        res = self.make_jsonrpc_request('/get_featured_products', {})
        items = res['featured_products2']
        self.assertEqual([i['product'] for i in items], [self.product.id])
        self.assertEqual(items[0]['name'], 'Diva Ctrl Product')

    def test_featured_unpublished_list_hidden(self):
        self.featured.website_published = False
        res = self.make_jsonrpc_request('/get_featured_product', {})
        self.assertEqual(res['featured_products1'], [])

    # ---- http routes
    def test_shop_collection_data(self):
        with patch.object(self.registry['ir.ui.view'], '_render_template',
                          return_value='<div>British Backpacks</div>') as render:
            res = self.url_open('/shop_collection_data')
        self.assertEqual(res.status_code, 200)
        self.assertIn('British Backpacks', res.text)
        # the controller passed the 3 hard-coded collections to the template
        args = render.call_args[0]
        self.assertEqual(args[0], 'theme_diva.dynamic_shop_collection_banner')
        self.assertEqual(len(args[1]['collections']), 3)

    def test_diva_index_main_product_data(self):
        with patch.object(self.registry['ir.ui.view'], '_render_template',
                          return_value='<div>products</div>') as render:
            res = self.url_open('/diva_index_main_product_data')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(render.call_args[0][0],
                         'theme_diva.diva_index_main_product_dynamic')
