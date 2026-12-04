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
from ast import literal_eval
from datetime import datetime, timedelta

from odoo.exceptions import AccessError, ValidationError
from lxml import html
import json

from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSavora(TransactionCase):
    def test_review_access(self):
        reviews = self.env['theme.restaurant.review']
        public = self.env.ref('base.public_user')
        with self.assertRaises(AccessError):
            reviews.with_user(public).search([])
        with self.assertRaises(AccessError), self.cr.savepoint():
            reviews.with_user(public).create({'name': 'Visitor', 'review_text': 'Review'})
        editor = self.env['res.users'].create({
            'name': 'Savora editor', 'login': 'savora_editor',
            'group_ids': [(6, 0, self.env.ref('website.group_website_designer').ids)],
        })
        review = reviews.with_user(editor).create({'name': 'Editor', 'review_text': 'Dinner'})
        review.write({'is_published': False})
        review.unlink()

    def test_review_publication_and_archive(self):
        reviews = self.env['theme.restaurant.review']
        review = reviews.create({
            'name': 'Guest', 'review_text': 'Excellent dinner.',
        })
        self.assertEqual(review.rating, 5)
        self.assertTrue(review.is_published)
        self.assertTrue(review.review_date)
        review.active = False
        self.assertFalse(reviews.search([('id', '=', review.id)]))
        self.assertEqual(reviews.with_context(active_test=False).search([
            ('id', '=', review.id),
        ]), review)

    def test_booking_action_uses_website_marker(self):
        website = self.env.ref('base.default_website')
        start = datetime.utcnow() + timedelta(days=30)
        booking = self.env['calendar.event'].create({
            'name': 'Renamed guest booking', 'start': start,
            'stop': start + timedelta(hours=1.5),
            'savora_website_id': website.id,
        })
        unrelated = self.env['calendar.event'].create({
            'name': 'Reservation planning meeting', 'start': start,
            'stop': start + timedelta(hours=1),
        })
        action = self.env.ref('theme_savora_restaurant.action_savora_bookings_filtered')
        results = self.env['calendar.event'].search(literal_eval(action.domain))
        self.assertIn(booking, results)
        self.assertNotIn(unrelated, results)

    def test_reservation_settings_round_trip(self):
        settings = self.env['res.config.settings'].create({
            'reservation_start_time': 18.5,
            'reservation_end_time': 22.0,
            'reservation_slot_interval': 45,
        })
        settings.set_values()
        parameters = self.env['ir.config_parameter'].sudo()
        self.assertEqual(parameters.get_float('restaurant.reservation_start_time'), 18.5)
        self.assertEqual(parameters.get_float('restaurant.reservation_end_time'), 22.0)
        self.assertEqual(parameters.get_int('restaurant.reservation_slot_interval'), 45)

    def test_invalid_reservation_settings(self):
        for values in (
            {'reservation_start_time': -1},
            {'reservation_end_time': 24},
            {'reservation_start_time': 23, 'reservation_end_time': 17},
            {'reservation_slot_interval': 0},
            {'reservation_slot_interval': -30},
        ):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.env['res.config.settings'].create(values)


@tagged('post_install', '-at_install')
class TestSavoraPages(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env.ref('base.default_website')
        theme = cls.env['ir.module.module'].search([
            ('name', '=', 'theme_savora_restaurant'),
        ])
        theme._theme_load(website)

    def test_invalid_slot_schedule(self):
        self.env['ir.config_parameter'].sudo().set_int(
            'restaurant.reservation_slot_interval', 0,
        )
        response = self.url_open('/reservations/get_slots', data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call',
            'params': {'date_str': '2026-12-01'}, 'id': 1,
        }), headers={'Content-Type': 'application/json'})
        self.assertEqual(response.json()['result'], {'error': 'Invalid reservation schedule'})

    def test_public_pages_and_contact_navigation(self):
        for url in ('/', '/shop', '/contactus', '/shop/wishlist', '/reservations', '/menu', '/story', '/gallery', '/reviews'):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, url)
            page = html.fromstring(response.content)
            self.assertFalse(page.xpath('//header//a[@href="/contactus"]'), url)
            self.assertFalse(page.xpath('//div[@id="offcanvasSavoraMenu"]//a[@href="/contactus"]'), url)
            self.assertTrue(page.xpath('//footer//a[@href="/contactus"]'), url)
            self.assertFalse(page.xpath('//i[contains(concat(" ", @class, " "), " fa ")]'), url)

    def test_guest_review_submission(self):
        page = html.fromstring(self.url_open('/reviews').content)
        token = page.xpath('//form[@action="/reviews/submit"]//input[@name="csrf_token"]/@value')[0]
        values = {'csrf_token': token, 'name': 'Regression guest', 'rating': '4', 'review_text': 'Excellent food.'}
        response = self.url_open('/reviews/submit', data=values)
        self.assertEqual(response.status_code, 200)
        review = self.env['theme.restaurant.review'].search([('name', '=', 'Regression guest')])
        self.assertEqual(len(review), 1)
        self.assertEqual(review.rating, 4)
        self.assertFalse(review.is_published)
        for rating in ('invalid', '0', '6'):
            response = self.url_open('/reviews/submit', data=dict(values, rating=rating))
            self.assertIn('error=invalid', response.url)
        self.assertEqual(self.env['theme.restaurant.review'].search_count([('name', '=', 'Regression guest')]), 1)

    def test_reservation_submission(self):
        page = html.fromstring(self.url_open('/reservations').content)
        token = page.xpath('//input[@id="savoraCsrf"]/@value')[0]
        booking_date = (datetime.utcnow() + timedelta(days=30)).strftime('%Y-%m-%d')
        result = self.make_jsonrpc_request('/reservations/submit', {
            'csrf_token': token,
            'date': booking_date, 'time': '06:00 PM', 'name': 'Reservation guest',
            'party_size': '2', 'notes': 'Window table', 'phone': '123456789',
            'email': 'savora-regression@example.com',
        })
        self.assertTrue(result['success'])
        event = self.env['calendar.event'].browse(result['event_id'])
        self.assertEqual(event.duration, 1.5)
        self.assertIn('Reservation guest', event.name)
        self.assertIn('savora-regression@example.com', event.description)
        self.assertEqual(result['reference'], f'SAV-{event.id:06d}')
        self.assertTrue(event.savora_website_id)
        slots = self.make_jsonrpc_request('/reservations/get_slots', {'date_str': booking_date})
        self.assertNotIn('06:00 PM', slots['available_times'])
        self.assertNotIn('06:30 PM', slots['available_times'])
        # A second request must not create another booking for the same slot.
        duplicate = self.make_jsonrpc_request('/reservations/submit', {
            'csrf_token': token, 'date': booking_date, 'time': '06:00 PM',
            'name': 'Duplicate guest', 'party_size': '2',
            'email': 'duplicate@example.com',
        })
        self.assertIn('error', duplicate)
        self.assertFalse(self.env['calendar.event'].search([
            ('name', 'ilike', 'Duplicate guest'),
        ]))

    def test_product_icons(self):
        self.assertIn('product.wishlist', self.env.registry)
        self.assertTrue(self.env.ref('website_sale.header_wishlist_link'))
        product = self.env['product.template'].create({
            'name': 'Savora dinner', 'sale_ok': True, 'is_published': True,
        })
        response = self.url_open(product.website_url)
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertTrue(page.xpath('//i[@data-icon="favorite"]'))
        for icon in ('oi_twitter', 'oi_facebook', 'oi_instagram'):
            self.assertTrue(page.xpath('//i[@data-icon=$icon]', icon=icon))

    def test_reservation_rejects_missing_csrf_and_invalid_input(self):
        result = self.make_jsonrpc_request('/reservations/submit', {})
        self.assertIn('error', result)
        page = html.fromstring(self.url_open('/reservations').content)
        token = page.xpath('//input[@id="savoraCsrf"]/@value')[0]
        result = self.make_jsonrpc_request('/reservations/submit', {
            'csrf_token': token, 'date': 'invalid', 'party_size': '-1',
        })
        self.assertIn('error', result)
