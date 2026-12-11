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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
import re
from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestThemeCoffeeShopBooking(TransactionCase):
    """Unit tests for the Coffee Shop table booking model and security rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Booking = cls.env['coffee.table.booking']
        cls.existing_partner = cls.env['res.partner'].create({
            'name': 'Existing Customer',
            'email': 'existing.vip@example.com',
        })
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Coffee Portal Guest',
            'login': 'coffee_portal_guest',
            'email': 'coffee.portal@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

    def test_booking_sequence_and_workflow(self):
        """Verify booking sequence assignment, time parsing, and state transitions."""
        booking = self.Booking.create({
            'customer_name': 'Alice Espresso',
            'email': 'alice@example.com',
            'phone': '555-0101',
            'booking_date': date.today(),
            'booking_time': '14:30',
            'guest_count': 4,
            'table_count': 2,
        })
        self.assertTrue(booking.name.startswith('TB/'))
        self.assertEqual(booking.state, 'draft')

        booking.action_confirm()
        self.assertEqual(booking.state, 'confirmed')

        booking.action_done()
        self.assertEqual(booking.state, 'done')

        booking.action_cancel()
        self.assertEqual(booking.state, 'cancelled')

        booking.action_draft()
        self.assertEqual(booking.state, 'draft')

    def test_booking_validation_constraints(self):
        """Invalid time strings or non-positive counts must raise ValidationError."""
        with self.assertRaises(ValidationError):
            self.Booking.create({
                'customer_name': 'Bad Time',
                'email': 'badtime@example.com',
                'phone': '555-0102',
                'booking_time': 'not-a-time',
            })

        with self.assertRaises(ValidationError):
            self.Booking.create({
                'customer_name': 'Zero Guests',
                'email': 'zero@example.com',
                'phone': '555-0103',
                'guest_count': 0,
            })

        with self.assertRaises(ValidationError):
            self.Booking.create({
                'customer_name': 'Zero Tables',
                'email': 'zerotable@example.com',
                'phone': '555-0104',
                'table_count': 0,
            })

    def test_public_user_does_not_attach_existing_partner(self):
        """Public users creating a booking must not attach arbitrary partners by email."""
        public_user = self.env.ref('base.public_user')
        booking = self.Booking.with_user(public_user).with_context(
            mail_create_nosubscribe=True,
            mail_create_nolog=True,
        ).create({
            'customer_name': 'Anonymous Guest',
            'email': self.existing_partner.email,
            'phone': '555-0199',
            'booking_time': '10:00 AM',
        })
        self.assertFalse(booking.partner_id)
        self.assertFalse(booking.user_id)

    def test_portal_user_isolated_to_own_bookings(self):
        """Portal users can create/read own bookings but cannot read others' bookings."""
        other_booking = self.Booking.create({
            'customer_name': 'Private Guest',
            'email': self.existing_partner.email,
            'phone': '555-0200',
        })
        own_booking = self.Booking.with_user(self.portal_user).with_context(
            mail_create_nosubscribe=True,
            mail_create_nolog=True,
        ).create({
            'customer_name': 'Coffee Portal Guest',
            'email': 'coffee.portal@example.com',
            'phone': '555-0201',
        })
        self.assertEqual(own_booking.partner_id, self.portal_user.partner_id)
        self.assertEqual(own_booking.with_user(self.portal_user).customer_name, 'Coffee Portal Guest')
        with self.assertRaises(AccessError):
            other_booking.with_user(self.portal_user).read(['customer_name'])


@tagged('post_install', '-at_install')
class TestThemeCoffeeShopWebsite(HttpCase):
    """HTTP tests for Coffee Shop website pages, menu, snippets, and reservation endpoints."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website', raise_if_not_found=False) or cls.env['website'].search([], limit=1)
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_coffee_shop')], limit=1)
        cls.website.theme_id = theme
        theme.with_context(website_id=cls.website.id, apply_new_theme=True)._theme_load(cls.website)
        cls.category = cls.env['product.public.category'].create({
            'name': 'Test Espresso Category',
        })
        cls.product = cls.env['product.template'].create({
            'name': 'Test Single Origin Roast',
            'list_price': 12.5,
            'website_published': True,
            'sale_ok': True,
            'public_categ_ids': [(4, cls.category.id)],
        })
        cls.vip_partner = cls.env['res.partner'].create({
            'name': 'VIP Partner',
            'email': 'vip.coffee@example.com',
        })

    def test_website_pages_and_menu_routes(self):
        """Custom theme pages, menu, snippets, and shop pages render HTTP 200."""
        for route in ('/', '/about', '/feature', '/book-a-table', '/reservation', '/menu', '/shop', '/contactus'):
            res = self.url_open(route)
            self.assertEqual(res.status_code, 200, f'Expected 200 OK for {route}')

        cat_res = self.url_open(f'/menu/category/{self.category.id}')
        self.assertEqual(cat_res.status_code, 200)
        self.assertIn(b'Test Single Origin Roast', cat_res.content)

    def test_website_menus_and_snippets_registered(self):
        """Verify Coffee Shop menus and snippet templates exist."""
        menu_urls = self.env['website.menu'].search([]).mapped('url')
        for expected_url in ('/menu', '/about', '/book-a-table', '/feature'):
            self.assertIn(expected_url, menu_urls)

        snippets_view = self.env.ref('theme_coffee_shop.coffee_shop_snippets')
        self.assertIn('banner.png', snippets_view.arch)
        self.assertNotIn('banner.jpg', snippets_view.arch)

    def test_jsonrpc_and_http_table_booking_endpoints(self):
        """Verify JSON-RPC and HTTP POST reservation endpoints and validation."""
        # 1. Valid JSON-RPC submission
        payload = {
            'jsonrpc': '2.0',
            'method': 'call',
            'params': {
                'name': 'Web Guest',
                'email': self.vip_partner.email,
                'phone': '555-0301',
                'persons': 3,
                'tables': 1,
                'date': str(date.today()),
                'time': '11:00 AM',
                'notes': 'Window seat please',
            },
            'id': 1,
        }
        res = self.url_open(
            '/coffee/book_table/submit',
            data=json.dumps(payload),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json().get('result', {})
        self.assertTrue(body.get('success'))
        booking = self.env['coffee.table.booking'].browse(body['booking_id'])
        self.assertTrue(booking.exists())
        self.assertEqual(booking.guest_count, 3)
        self.assertFalse(booking.partner_id)

        # 2. Invalid JSON-RPC submission returns clean user-facing error without traceback
        bad_payload = dict(payload, params={'name': 'No Email', 'email': 'invalid', 'phone': '555'})
        bad_res = self.url_open(
            '/coffee/book_table/submit',
            data=json.dumps(bad_payload),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(bad_res.status_code, 200)
        bad_body = bad_res.json().get('result', {})
        self.assertTrue(bad_body.get('error'))
        self.assertNotIn('Traceback', bad_body['error'])

        # 3. HTTP POST submission with CSRF token from /book-a-table
        page_res = self.url_open('/book-a-table')
        match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', page_res.content)
        self.assertIsNotNone(match, 'CSRF token should be rendered on /book-a-table form')
        csrf_token = match.group(1).decode()

        post_res = self.url_open(
            '/coffee/book_table',
            data={
                'csrf_token': csrf_token,
                'name': 'HTTP Fallback Guest',
                'email': 'fallback@example.com',
                'phone': '555-0302',
                'persons': '2',
                'tables': '1',
                'date': str(date.today()),
                'time': '02:00 PM',
            },
            allow_redirects=False,
        )
        self.assertEqual(post_res.status_code, 303)
        self.assertIn('/book-a-table?submitted=1&ref=TB', post_res.headers.get('Location', ''))

