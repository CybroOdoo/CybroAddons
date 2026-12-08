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
from urllib.parse import urlencode

from lxml import html as lxml_html
from odoo.tests import HttpCase, tagged

from .common import make_image


@tagged('post_install', '-at_install')
class TestAutoflyController(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._apply_theme()
        cls.brand = cls.env['car.brand'].create(
            {'name': 'Autofly Brand X', 'image': make_image(cls.env)})
        cls.suv = cls.env['car.types'].create(
            {'name': 'Autofly SUV X', 'image': make_image(cls.env)})
        cls.sedan = cls.env['car.types'].create(
            {'name': 'Autofly Sedan X', 'image': make_image(cls.env)})
        cls.car_a = cls._make_car(
            'Autofly Car A', 1000, '2020', 'Kochi', cls.brand, cls.suv)
        cls.car_b = cls._make_car(
            'Autofly Car B', 2000, '2021', 'Thrissur', cls.brand, cls.sedan)
        cls.car_hidden = cls._make_car(
            'Autofly Car Hidden', 1000, '2020', 'Kochi', cls.brand, cls.suv,
            published=False)

    # ---- helpers -------------------------------------------------------
    @classmethod
    def _apply_theme(cls):
        """Theme views are copied to a website only once the theme is applied."""
        website = cls.env['website'].search([], limit=1)
        theme = cls.env['ir.module.module'].search(
            [('name', '=', 'theme_autofly')])
        if hasattr(theme, '_theme_load'):
            theme._theme_load(website)
        else:
            theme.with_context(website_id=website.id).button_choose_theme()

    @classmethod
    def _make_car(cls, name, price, model, location, brand, car_type,
                  published=True, **extra):
        return cls.env['product.template'].create({
            'name': name,
            'list_price': price,
            'car_model': model,
            'location': location,
            'car_brand_id': brand.id,
            'car_type_id': car_type.id,
            'is_published': published,
            **extra,
        })

    def _rpc(self, route, params=None):
        response = self.url_open(
            route,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call',
                             'params': params or {}}),
            headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn('error', payload, payload.get('error'))
        return payload['result']

    def _search(self, **params):
        response = self.url_open('/cars-search?' + urlencode(params))
        self.assertEqual(response.status_code, 200)
        return response.text

    def _csrf_token(self):
        """Read the CSRF token of the service form, as a browser would."""
        page = lxml_html.fromstring(self.url_open('/service').content)
        return page.xpath(
            '//form[@action="/autofly/service"]'
            '//input[@name="csrf_token"]/@value')[0]

    # ---- static pages --------------------------------------------------
    def test_static_pages(self):
        for route in ('/about', '/portfolio', '/team', '/service'):
            with self.subTest(route=route):
                self.assertEqual(self.url_open(route).status_code, 200)

    # ---- /blog_snippet -------------------------------------------------
    def test_blog_snippet(self):
        blog = self.env['blog.blog'].create({'name': 'Autofly Blog'})
        for i in range(1, 5):
            self.env['blog.post'].create({
                'name': f'Autofly Post {i}', 'subtitle': f'Sub {i}',
                'blog_id': blog.id, 'is_published': True})
        self.env['blog.post'].create({
            'name': 'Autofly Unpublished', 'blog_id': blog.id,
            'is_published': False})
        result = self._rpc('/blog_snippet')
        self.assertEqual(len(result), 3)
        self.assertEqual([r['name'] for r in result],
                         ['Autofly Post 4', 'Autofly Post 3', 'Autofly Post 2'])
        for key in ('name', 'subtitle', 'published_date', 'website_url',
                    'autofly_cover_url'):
            self.assertIn(key, result[0])

    def test_blog_page_uses_post_cover(self):
        blog = self.env['blog.blog'].create({'name': 'Autofly Cover Blog'})
        cover = '/theme_autofly/static/src/assets/test_cover.png'
        self.env['blog.post'].create({
            'name': 'Autofly Covered', 'blog_id': blog.id,
            'is_published': True,
            'cover_properties': json.dumps(
                {'background-image': "url('%s')" % cover})})
        self.env['blog.post'].create({
            'name': 'Autofly Uncovered', 'blog_id': blog.id,
            'is_published': True})
        response = self.url_open('/blog/%d' % blog.id)
        self.assertEqual(response.status_code, 200)
        self.assertIn('src="%s"' % cover, response.text)
        self.assertIn('Autofly Uncovered', response.text)

    # ---- /get_testimonial ----------------------------------------------
    def _make_testimonials(self, count):
        partners = self.env['res.partner'].create(
            [{'name': f'Autofly Reviewer {i}'} for i in range(count)])
        return self.env['autofly.testimonial'].create([
            {'partner_id': p.id, 'rating': '4', 'review': f'Review {p.name}'}
            for p in partners])

    def test_get_testimonial_empty(self):
        self.env['autofly.testimonial'].search([]).unlink()
        self.assertEqual(self._rpc('/get_testimonial'), {})

    def test_get_testimonial_slides(self):
        self.env['autofly.testimonial'].search([]).unlink()
        self._make_testimonials(4)
        result = self._rpc('/get_testimonial')
        self.assertEqual(set(result), {'slide1', 'slide2'})
        self.assertEqual(len(result['slide1']), 3)
        self.assertEqual(len(result['slide2']), 1)
        first = result['slide1'][0]
        self.assertEqual(first['name'], 'Autofly Reviewer 3')  # newest first
        self.assertEqual(first['rating'], '4')
        self.assertEqual(first['review'], 'Review Autofly Reviewer 3')
        self.assertTrue(first['partner_id'])

    def test_get_testimonial_exact_multiple_of_three(self):
        self.env['autofly.testimonial'].search([]).unlink()
        self._make_testimonials(3)
        self.assertEqual(set(self._rpc('/get_testimonial')), {'slide1'})

    def test_get_testimonial_limit_twelve(self):
        self.env['autofly.testimonial'].search([]).unlink()
        self._make_testimonials(14)
        result = self._rpc('/get_testimonial')
        self.assertEqual(len(result), 4)
        self.assertEqual(sum(len(v) for v in result.values()), 12)

    # ---- /autofly/service ----------------------------------------------
    def test_service_booking_post(self):
        response = self.url_open('/autofly/service', data={
            'name': 'Jane Doe', 'email': 'jane@example.com',
            'description': 'Brake check',
            'csrf_token': self._csrf_token()})
        self.assertEqual(response.status_code, 200)
        booking = self.env['service.booking'].search(
            [('name', '=', 'Jane Doe')])
        self.assertEqual(len(booking), 1)
        self.assertEqual(booking.email, 'jane@example.com')
        self.assertEqual(booking.description, 'Brake check')
        self.assertTrue(booking.reference.startswith('SB'))

    def test_service_booking_without_name(self):
        count = self.env['service.booking'].search_count([])
        self.url_open('/autofly/service', data={
            'name': '  ', 'email': 'x@example.com',
            'csrf_token': self._csrf_token()})
        self.assertEqual(self.env['service.booking'].search_count([]), count)

    def test_service_booking_get_not_allowed(self):
        response = self.url_open('/autofly/service?' + urlencode(
            {'name': 'John Get', 'email': 'g@example.com'}))
        self.assertIn(response.status_code, (404, 405))
        self.assertEqual(
            self.env['service.booking'].search_count(
                [('name', '=', 'John Get')]), 0)

    # ---- /cars-search --------------------------------------------------
    def test_search_without_filters(self):
        html = self._search()
        self.assertIn('Autofly Car A', html)
        self.assertIn('Autofly Car B', html)
        self.assertNotIn('Autofly Car Hidden', html)

    def test_search_blank_filters_are_ignored(self):
        html = self._search(**{
            'car-selection': '', 'car-type-selection': ' ',
            'car-price': '', 'car-model': '  ', 'car-location': ''})
        self.assertIn('Autofly Car A', html)
        self.assertIn('Autofly Car B', html)

    def test_search_by_brand(self):
        other = self.env['car.brand'].create(
            {'name': 'Other Brand', 'image': make_image(self.env)})
        self._make_car('Autofly Car Other', 10, '1999', 'Delhi', other,
                       self.suv)
        html = self._search(**{'car-selection': str(self.brand.id)})
        self.assertIn('Autofly Car A', html)
        self.assertNotIn('Autofly Car Other', html)

    def test_search_by_type(self):
        html = self._search(**{'car-type-selection': str(self.suv.id)})
        self.assertIn('Autofly Car A', html)
        self.assertNotIn('Autofly Car B', html)

    def test_search_by_price(self):
        html = self._search(**{'car-price': '2000'})
        self.assertIn('Autofly Car B', html)
        self.assertNotIn('Autofly Car A', html)

    def test_search_by_model(self):
        for value in ('2020', '2020.0'):
            html = self._search(**{'car-model': value})
            self.assertIn('Autofly Car A', html)
            self.assertNotIn('Autofly Car B', html)

    def test_search_invalid_values_are_ignored(self):
        html = self._search(**{
            'car-selection': 'abc', 'car-type-selection': 'x',
            'car-price': 'cheap', 'car-model': 'new'})
        self.assertIn('Autofly Car A', html)
        self.assertIn('Autofly Car B', html)

    def test_search_by_location(self):
        html = self._search(**{'car-location': 'thris'})
        self.assertIn('Autofly Car B', html)
        self.assertNotIn('Autofly Car A', html)

    def test_search_all_filters_and_no_result(self):
        html = self._search(**{
            'car-selection': str(self.brand.id),
            'car-type-selection': str(self.suv.id),
            'car-price': '1000', 'car-model': '2020',
            'car-location': 'koch'})
        self.assertEqual(html.count('Autofly Car Hidden'), 0)
        html = self._search(**{'car-location': 'no-such-place'})
        self.assertNotIn('Autofly Car A', html)

    # ---- /get_product_tab, /find_car -----------------------------------
    def test_get_product_tab(self):
        self._make_car('Autofly Popular', 5, '2022', 'Kochi', self.brand,
                       self.suv, popular_product=True)
        html = self._rpc('/get_product_tab')
        self.assertIn('Autofly Popular', html)
        self.assertNotIn('Autofly Car A', html)

    def test_find_car(self):
        for i in range(1, 8):
            self.env['car.types'].create(
                {'name': f'Findcar Type {i}', 'image': make_image(self.env)})
        html = self._rpc('/find_car')
        self.assertIn('Findcar Type 7', html)
        self.assertNotIn('Findcar Type 1', html)  # only the latest 6 shown

    # ---- /get_searched_car ---------------------------------------------
    def test_get_searched_car(self):
        result = self._rpc('/get_searched_car')
        self.assertNotIn('error', result)
        self.assertIn({'id': self.brand.id, 'name': 'Autofly Brand X'},
                      result['brand'])
        self.assertIn({'id': self.suv.id, 'name': 'Autofly SUV X'},
                      result['type'])

    # ---- /get_service_product ------------------------------------------
    def test_get_service_product(self):
        self.env['product.template'].create({
            'name': 'Autofly Service', 'type': 'service', 'list_price': 50,
            'description_sale': 'Full service', 'is_published': True})
        self.env['product.template'].create({
            'name': 'Autofly Unpub Service', 'type': 'service',
            'is_published': False})
        self.env['product.template'].create({
            'name': 'Autofly Goods', 'type': 'consu', 'is_published': True})
        result = self._rpc('/get_service_product')
        names = [r['name'] for r in result]
        self.assertIn('Autofly Service', names)
        self.assertNotIn('Autofly Unpub Service', names)
        self.assertNotIn('Autofly Goods', names)
        row = next(r for r in result if r['name'] == 'Autofly Service')
        self.assertEqual(row['description_sale'], 'Full service')
        self.assertEqual(row['list_price'], 50)
        for key in ('id', 'website_url'):
            self.assertIn(key, row)

    # ---- /get_garage_car -----------------------------------------------
    def test_get_garage_car(self):
        garage = self.env['car.garage'].create(
            {'name': 'Autofly Garage X', 'image': make_image(self.env)})
        result = self._rpc('/get_garage_car')
        self.assertIn(
            {'id': garage.id, 'name': 'Autofly Garage X'},
            result['car_garages'])
        self.assertIn(self.suv.id, [t['id'] for t in result['car_types']])
        self.assertTrue(
            all({'id', 'image', 'name'} <= set(t) for t in result['car_types']))
