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
import inspect
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import call, patch

from odoo import fields
from odoo.http import Response
from odoo.tests import HttpCase, TransactionCase, tagged

from ..controllers import popular_post


@tagged('post_install', '-at_install')
class TestFugeSnippets(HttpCase):
    """Exercise the actual public routes, including publication boundaries."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.other_website = cls.env['website'].create({'name': 'Fuge other website'})
        cls.env['product.template'].search([
            ('website_published', '=', True),
        ]).write({'is_published': False})
        cls.env['blog.post'].search([]).write({'is_published': False})
        cls.products = cls.env['product.template'].create([
            {
                'name': f'Fuge product {index}',
                'website_id': cls.website.id,
                'is_published': True,
                'sale_ok': True,
                'list_price': 20 + index,
            }
            for index in range(10)
        ])
        cls.blog = cls.env['blog.blog'].create({
            'name': 'Fuge blog', 'website_id': cls.website.id,
        })
        now = fields.Datetime.now()
        cls.posts = cls.env['blog.post'].create([
            {
                'name': f'Fuge post {index}',
                'blog_id': cls.blog.id,
                'is_published': True,
                'published_date': now - timedelta(days=index + 1),
                'content': '<p>Published article.</p>',
            }
            for index in range(6)
        ])

    def _rpc(self, route):
        response = self.url_open(
            route,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}, 'id': 1}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn('error', payload, payload)
        return payload['result']

    def test_product_limit_and_public_payload(self):
        products = self._rpc('/get_main_product')
        self.assertEqual(len(products), 8)
        self.assertTrue(set(item['id'] for item in products) <= set(self.products.ids))
        for product in products:
            self.assertTrue(product['website_url'].startswith('/shop/'))
            self.assertTrue(product['display_name'])
            self.assertIsInstance(product['price'], str)

    def test_products_exclude_unpublished_unsaleable_and_other_website(self):
        self.products[0].is_published = False
        self.products[1].sale_ok = False
        self.products[2].website_id = self.other_website
        products = self._rpc('/get_main_product')
        self.assertEqual(
            {item['id'] for item in products}, set(self.products[3:].ids),
        )

    def test_latest_posts_order_limit_and_date_labels(self):
        posts = self._rpc('/get_blog_post')
        self.assertEqual([post['id'] for post in posts], self.posts[:4].ids)
        for post in posts:
            self.assertTrue(post['website_url'].startswith('/blog/'))
            self.assertTrue(post['published_date_label'])

    def test_posts_exclude_unpublished_future_and_other_website(self):
        self.posts[0].is_published = False
        self.posts[1].published_date = fields.Datetime.now() + timedelta(days=1)
        other_blog = self.env['blog.blog'].create({
            'name': 'Other blog', 'website_id': self.other_website.id,
        })
        self.posts[2].blog_id = other_blog
        posts = self._rpc('/get_blog_post')
        self.assertEqual([post['id'] for post in posts], self.posts[3:].ids)

    def test_contact_thank_you_is_public(self):
        response = self.url_open('/contactus-thank-you')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response.headers['Content-Type'])

    # noinspection PyUnresolvedReferences
    def test_popular_posts_filter_on_index_and_article(self):
        self.posts[0].is_published = False
        self.posts[1].published_date = fields.Datetime.now() + timedelta(days=1)
        other_blog = self.env['blog.blog'].create({
            'name': 'Other popular blog', 'website_id': self.other_website.id,
        })
        self.posts[2].blog_id = other_blog
        controller = popular_post.WebsiteBlogInherit()
        for method, args in [('blog', ()), ('blog_post', (self.blog, self.posts[3]))]:
            with self.subTest(route=method):
                response = Response(qcontext={})
                with patch.object(popular_post, 'request', SimpleNamespace(
                    env=self.env(context=dict(self.env.context, website_id=self.website.id)),
                )), patch.object(popular_post.WebsiteBlog, method, return_value=response):
                    endpoint = getattr(popular_post.WebsiteBlogInherit, method)
                    result = inspect.unwrap(endpoint)(controller, *args)
                self.assertIs(result, response)
                self.assertEqual(result.qcontext['posts_popular'], self.posts[3:])

    # noinspection PyUnresolvedReferences
    def test_popular_posts_skip_response_without_qcontext(self):
        """Responses without a qcontext (e.g. redirects) are returned as is."""
        controller = popular_post.WebsiteBlogInherit()
        for method, args in [('blog', ()), ('blog_post', (self.blog, self.posts[3]))]:
            with self.subTest(route=method):
                response = SimpleNamespace()
                with patch.object(popular_post, 'request', SimpleNamespace(
                    env=self.env(context=dict(self.env.context, website_id=self.website.id)),
                )), patch.object(popular_post.WebsiteBlog, method, return_value=response):
                    endpoint = getattr(popular_post.WebsiteBlogInherit, method)
                    result = inspect.unwrap(endpoint)(controller, *args)
                self.assertIs(result, response)
                self.assertFalse(hasattr(result, 'qcontext'))

@tagged('post_install', '-at_install')
class TestFugeTheme(TransactionCase):
    """Check the installation hook and validate real inherited website views."""

    # noinspection PyUnresolvedReferences
    def test_post_copy_selects_three_column_grid(self):
        utils = self.env['theme.utils']
        with patch.object(type(utils), 'enable_view') as enable, patch.object(
            type(utils), 'disable_view',
        ) as disable:
            utils._theme_fuge_post_copy(self.env.ref('base.module_theme_fuge'))
        self.assertEqual(enable.call_args_list, [
            call('website_blog.opt_blog_sidebar_show'),
            call('website_blog.opt_blog_grid_columns_3'),
            call('website_blog.opt_posts_loop_show_author'),
        ])
        disable.assert_called_once_with('website_blog.opt_blog_list_view')

    def test_theme_views_can_be_loaded_on_website(self):
        website = self.env['website'].search([], limit=1)
        theme = self.env.ref('base.module_theme_fuge')
        website.theme_id = theme
        theme.with_context(website_id=website.id)._theme_load(website)
        self.env.flush_all()
        self.assertTrue(self.env['ir.ui.view'].search_count([
            ('website_id', '=', website.id),
            ('key', '=', 'theme_fuge.Fuge_blog'),
        ]))