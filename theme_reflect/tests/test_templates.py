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

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.tests import tagged

from .common import ReflectCommon

SNIPPETS = [
    's_reflect_categories',
    's_reflect_editorial',
    's_reflect_features',
    's_reflect_hero',
    's_reflect_newsletter',
    's_reflect_products',
    's_reflect_style_stories',
    's_reflect_cleaner_shopping',
]


@tagged('post_install', '-at_install')
class TestTemplates(ReflectCommon):

    def _assert_pages_load(self, product):
        for url in ('/', '/shop', product.website_url):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertIn('reflect_cart_btn', response.text, url)

    def test_pages_render(self):
        product = self._create_product('Reflect Page Product')
        self._assert_pages_load(product)
        self.assertIn('Reflect Page Product', self.url_open('/').text)

    def test_homepage_without_products(self):
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Curated Essentials', response.text)

    def test_snippets_render_with_and_without_products(self):
        for with_product in (False, True):
            if with_product:
                self._create_product('Reflect Snippet Product')
            with MockRequest(self.env, website=self.website):
                env = self.env(context={'website_id': self.website.id})
                for name in SNIPPETS:
                    with self.subTest(snippet=name, with_product=with_product):
                        self.assertTrue(env['ir.qweb']._render(
                            'theme_reflect.%s' % name, {'website': self.website}))

    def test_categories_are_installed(self):
        for name in ('accessories', 'women', 'men', 'shoes'):
            self.assertTrue(self.env.ref('theme_reflect.category_%s' % name))
