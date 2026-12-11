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

from odoo.tests import HttpCase
from .common import EducationalData, edu_tagged


@edu_tagged
class TestEducationalRoutes(EducationalData, HttpCase):
    """End-to-end tests of the theme routes, called as a public visitor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_edu_data()

    def test_about_us_is_public(self):
        response = self.url_open('/about-us')
        self.assertEqual(response.status_code, 200)

    def test_about_us_menu(self):
        menu = self.env.ref('theme_educational.about_us_page_menu')
        self.assertEqual(menu.url, '/about-us')
        self.assertEqual(menu.parent_id, self.env.ref('website.main_menu'))

    def test_homepage_popular_courses(self):
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('popular_courses_section', response.text)

    def test_latest_products(self):
        data = self.make_jsonrpc_request('/latest_products', {})
        products = {item['id']: item for item in data['products']}
        self.assertIn(self.product.id, products)
        item = products[self.product.id]
        for key in ('name', 'list_price', 'rating_last_value', 'image_url',
                    'vendor_name', 'vendor_image_url', 'url'):
            self.assertIn(key, item)
        self.assertEqual(item['name'], 'Edu Product')
        self.assertLessEqual(len(products), 12)

    def test_latest_products_hides_unpublished(self):
        self.other_product.is_published = False
        data = self.make_jsonrpc_request('/latest_products', {})
        self.assertNotIn(self.other_product.id, [item['id'] for item in data['products']])

    def test_awards_stuff(self):
        data = self.make_jsonrpc_request('/awards_stuff', {})
        self.assertLessEqual(len(data['awards']), 6)
        for award in data['awards']:
            for key in ('id', 'name', 'image_url', 'url'):
                self.assertIn(key, award)

    def test_filter_courses_without_tag(self):
        html = self.make_jsonrpc_request('/popular_courses/filter', {})
        self.assertIn('Edu Course Tagged', html)
        self.assertIn('Edu Course Untagged', html)

    def test_filter_courses_with_tag(self):
        html = self.make_jsonrpc_request('/popular_courses/filter', {'tag_id': self.tag.id})
        self.assertIn('Edu Course Tagged', html)
        self.assertNotIn('Edu Course Untagged', html)

    def test_filter_courses_hides_unpublished(self):
        self.channel.is_published = False
        html = self.make_jsonrpc_request('/popular_courses/filter', {})
        self.assertNotIn('Edu Course Tagged', html)

    def test_shop_page(self):
        self.assertEqual(self.url_open('/shop').status_code, 200)

    def test_shop_category_filter(self):
        response = self.url_open(f'/shop?category_ids[]={self.category.id}')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Edu Product', response.text)
        self.assertNotIn('Edu Other Product', response.text)

    def test_shop_recent_filter_empty_session(self):
        response = self.url_open('/shop?recent=1')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Edu Product', response.text)

    def test_product_page_tracks_recently_viewed(self):
        self.assertEqual(self.url_open(self.product.website_url).status_code, 200)
        response = self.url_open('/shop?recent=1')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Edu Product', response.text)

    def test_slides_home(self):
        self.assertEqual(self.url_open('/slides').status_code, 200)

    def test_slides_tag_page(self):
        response = self.url_open(f'/slides/tag/{self.tag.id}')
        self.assertEqual(response.status_code, 200)

    def test_slides_legacy_all_redirects(self):
        response = self.url_open('/slides/all', allow_redirects=False)
        self.assertIn(response.status_code, (301, 302, 303, 307, 308))
        self.assertIn('/slides', response.headers['Location'])

    def test_channel_page(self):
        self.assertEqual(self.url_open(self.channel.website_url).status_code, 200)
