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
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools import SQL

from .common import make_image


@tagged('post_install', '-at_install')
class TestAutoflyModels(TransactionCase):

    def _car_type(self, name):
        return self.env['car.types'].create(
            {'name': name, 'image': make_image(self.env)})

    # ---- simple models -------------------------------------------------
    def test_car_brand_create(self):
        brand = self.env['car.brand'].create(
            {'name': 'Autofly Brand', 'image': make_image(self.env)})
        self.assertEqual(brand.name, 'Autofly Brand')
        self.assertTrue(brand.image)

    def test_car_garage_create(self):
        garage = self.env['car.garage'].create(
            {'name': 'Autofly Garage', 'image': make_image(self.env)})
        self.assertEqual(garage.name, 'Autofly Garage')
        self.assertTrue(garage.image)

    def test_testimonial_create_and_display_name(self):
        partner = self.env['res.partner'].create({'name': 'Review Customer'})
        testimonial = self.env['autofly.testimonial'].create({
            'partner_id': partner.id,
            'rating': '5',
            'review': 'Great service',
        })
        self.assertEqual(testimonial.display_name, 'Review Customer')
        self.assertEqual(testimonial.partner_name, 'Review Customer')
        self.assertEqual(testimonial.rating, '5')
        self.assertEqual(testimonial.review, 'Great service')

    def test_testimonial_public_read(self):
        partner = self.env['res.partner'].create({'name': 'Public Reader'})
        testimonial = self.env['autofly.testimonial'].create(
            {'partner_id': partner.id, 'rating': '4', 'review': 'Nice'})
        public = self.env.ref('base.public_user')
        record = testimonial.with_user(public)
        self.assertEqual(record.partner_name, 'Public Reader')
        self.assertEqual(record.review, 'Nice')

    def test_product_template_fields(self):
        brand = self.env['car.brand'].create(
            {'name': 'B', 'image': make_image(self.env)})
        car_type = self._car_type('T')
        product = self.env['product.template'].create({
            'name': 'Autofly Car',
            'popular_product': True,
            'car_type_id': car_type.id,
            'car_brand_id': brand.id,
            'car_model': '2024',
            'location': 'Thrissur',
            'mileage': '2000 KM',
            'transmission': 'Automatic',
            'fuel_type': 'Petrol',
        })
        self.assertTrue(product.popular_product)
        self.assertEqual(product.car_type_id, car_type)
        self.assertEqual(product.car_brand_id, brand)
        self.assertEqual(product.car_model, '2024')
        self.assertEqual(product.location, 'Thrissur')
        self.assertEqual(product.mileage, '2000 KM')
        self.assertEqual(product.transmission, 'Automatic')
        self.assertEqual(product.fuel_type, 'Petrol')

    # ---- car.types -----------------------------------------------------
    def test_car_type_product_count(self):
        type_a = self._car_type('Count A')
        type_b = self._car_type('Count B')
        self.env['product.template'].create([
            {'name': 'P1', 'car_type_id': type_a.id},
            {'name': 'P2', 'car_type_id': type_a.id},
            {'name': 'P3', 'car_type_id': type_b.id},
        ])
        counts = {r.id: r.product_count for r in (type_a | type_b)}
        self.assertEqual(counts[type_a.id], 2)
        self.assertEqual(counts[type_b.id], 1)

    def test_car_type_product_count_zero(self):
        self.assertEqual(self._car_type('Empty').product_count, 0)

    def test_car_type_action_view_products(self):
        car_type = self._car_type('Action')
        action = car_type.action_view_products()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['name'], 'Products')
        self.assertEqual(action['view_mode'], 'list')
        self.assertEqual(action['res_model'], 'product.template')
        self.assertEqual(action['domain'], [('car_type_id', '=', car_type.id)])
        self.assertEqual(action['context'], "{'create': False}")

    # ---- service.booking -----------------------------------------------
    def test_service_booking_sequence(self):
        booking = self.env['service.booking'].create(
            {'name': 'Oil change', 'email': 'a@b.com', 'description': 'x'})
        self.assertTrue(booking.reference.startswith('SB'))
        self.assertNotEqual(booking.reference, self.env._('New'))

    def test_service_booking_create_multi(self):
        bookings = self.env['service.booking'].create(
            [{'name': 'One'}, {'name': 'Two'}])
        self.assertEqual(len(bookings), 2)
        self.assertEqual(len(set(bookings.mapped('reference'))), 2)

    def test_service_booking_explicit_reference_kept(self):
        booking = self.env['service.booking'].create(
            {'name': 'Custom', 'reference': 'CUSTOM-001'})
        self.assertEqual(booking.reference, 'CUSTOM-001')

    def test_service_booking_new_reference_is_replaced(self):
        booking = self.env['service.booking'].create(
            {'name': 'Explicit new', 'reference': self.env._('New')})
        self.assertTrue(booking.reference.startswith('SB'))

    def test_service_booking_without_sequence_falls_back_to_new(self):
        with patch.object(type(self.env['ir.sequence']), 'next_by_code',
                          return_value=False):
            booking = self.env['service.booking'].create({'name': 'NoSeq'})
        self.assertEqual(booking.reference, self.env._('New'))

    # ---- blog.post cover -----------------------------------------------
    def test_blog_post_cover_url(self):
        blog = self.env['blog.blog'].create({'name': 'Cover Blog'})
        post = self.env['blog.post'].create(
            {'name': 'With cover', 'blog_id': blog.id})
        cases = (
            ("url('/website_blog/static/src/img/cover_5.jpg')",
             '/website_blog/static/src/img/cover_5.jpg'),
            ('url("/web/image/12-abc/cover.jpg")', '/web/image/12-abc/cover.jpg'),
            ('url(/plain/path.png)', '/plain/path.png'),
            ('none', False),
        )
        for background, expected in cases:
            with self.subTest(background=background):
                post.cover_properties = json.dumps(
                    {'background-image': background})
                self.assertEqual(post.autofly_cover_url, expected)

    def test_blog_post_cover_url_invalid_properties(self):
        blog = self.env['blog.blog'].create({'name': 'Cover Blog 2'})
        post = self.env['blog.post'].create(
            {'name': 'Broken cover', 'blog_id': blog.id})
        for value in ('not json', '[]', '{}', None):
            with self.subTest(value=value):
                # The website mixin refuses invalid JSON on write, so store
                # the raw value directly, like an old or broken record.
                post.flush_recordset()
                self.env.cr.execute(SQL(
                    'UPDATE blog_post SET cover_properties = %s WHERE id = %s',
                    value, post.id))
                post.invalidate_recordset()
                self.assertFalse(post.autofly_cover_url)
