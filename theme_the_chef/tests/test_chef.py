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
from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestChefBookings(TransactionCase):
    def test_batch_booking_sequence(self):
        bookings = self.env['website.bookings'].create([
            {'name': 'First guest'}, {'name': 'Second guest'},
        ])
        self.assertEqual(len(bookings), 2)
        self.assertEqual(len(set(bookings.mapped('booking'))), 2)
        self.assertNotIn('New', bookings.mapped('booking'))

    def test_public_booking_access(self):
        with self.assertRaises(AccessError):
            self.env['website.bookings'].with_user(self.env.ref('base.public_user')).search([])

    def test_internal_user_can_manage_bookings(self):
        user = new_test_user(self.env, login='chef_booking_user')
        bookings = self.env['website.bookings'].with_user(user)
        booking = bookings.create({'name': 'Restaurant guest'})
        self.assertEqual(bookings.search([('id', '=', booking.id)]), booking)
        booking.write({'persons': 3})
        self.assertEqual(booking.persons, 3)
        booking.unlink()
        self.assertFalse(booking.exists())


@tagged('post_install', '-at_install')
class TestChefWebsite(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_the_chef')])
        website = cls.env.ref('base.default_website')
        website.theme_id = theme
        theme._theme_load(website)
        snippets = ('about', 'banner', 'branches', 'happy', 'menu', 'reservation',
                    'special', 'special_left', 'team')
        view = cls.env['ir.ui.view'].create({
            'name': 'Chef migration test page', 'type': 'qweb',
            'key': 'theme_the_chef.migration_test_page',
            'arch_db': '<t t-name="theme_the_chef.migration_test_page">'
                       '<t t-call="website.layout"><div id="wrap">' +
                       ''.join(f'<t t-call="theme_the_chef.{name}"/>' for name in snippets) +
                       '</div></t></t>',
        })
        cls.env['website.page'].create({
            'name': 'Chef migration test', 'url': '/chef-migration-test',
            'view_id': view.id, 'website_id': cls.env.ref('base.default_website').id,
            'is_published': True,
        })

    def test_contact_page_uses_legacy_layout(self):
        response = self.url_open('/contactus')
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertTrue(page.xpath('//div[@id="wrap"][contains(@class,"chef-contact-page")]'))
        self.assertTrue(page.xpath('//form[@id="contactus_form"][@action="/website/form/"]'))
        self.assertFalse(page.xpath('//*[contains(@class,"s_faq_list")]'))
        self.assertFalse(page.xpath('//*[contains(@class,"s_form_aside")]'))
        self.assertTrue(page.xpath('//input[@name="email_from"]'))

    def test_homepage_and_snippets(self):
        response = self.url_open('/chef-migration-test')
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertTrue(page.xpath('//form[@action="/book_now"][@method="post"]'))
        self.assertTrue(page.xpath('//form[@action="/book_now"]//input[@name="csrf_token"]'))
        self.assertFalse(page.xpath('//html//html'))
        self.assertFalse(page.xpath('//*[contains(concat(" ", @class, " "), " fa ")]'))
        self.assertTrue(page.xpath('//footer//*[contains(@class,"subscribe-btn")]'))

    def test_booking_submission(self):
        page = html.fromstring(self.url_open('/chef-migration-test').content)
        token = page.xpath('//form[@action="/book_now"]//input[@name="csrf_token"]/@value')[0]
        values = {
            'csrf_token': token, 'name': 'Migration guest',
            'email': 'chef-test@example.com', 'phone': '+1 555 0100',
            'date': str(fields.Date.today() + timedelta(days=30)),
            'time': '18:30', 'persons': '2',
        }
        response = self.url_open('/book_now', data=values)
        self.assertEqual(response.status_code, 200)
        booking = self.env['website.bookings'].search([('name', '=', 'Migration guest')])
        self.assertEqual(len(booking), 1)
        self.assertEqual(booking.time, 18.5)
        invalid = self.url_open('/book_now', data=dict(values, time='invalid'))
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.env['website.bookings'].search_count([('name', '=', 'Migration guest')]), 1)
        self.assertEqual(self.url_open('/book_now', data=dict(values, csrf_token='invalid')).status_code, 400)

    def test_newsletter_subscription(self):
        self.assertIn('error', self.make_jsonrpc_request('/subscribe_newsletter', {'email': 'invalid'}))
        values = {'email': 'chef-newsletter@example.com'}
        result = self.make_jsonrpc_request('/subscribe_newsletter', values)
        self.assertTrue(result['success'])
        self.assertIn('error', self.make_jsonrpc_request('/subscribe_newsletter', values))
        contacts = self.env['mailing.contact'].search([('email', '=', values['email'])])
        self.assertEqual(len(contacts), 1)
        self.assertIn(self.env.ref('theme_the_chef.mailing_list_chef'), contacts.list_ids)

    def test_frontend_interactions(self):
        self.browser_js(
            '/chef-migration-test',
            """
            (async () => {
                const input = document.querySelector('.footer input[type="email"]');
                const button = document.querySelector('.footer .subscribe-btn');
                const warning = document.querySelector('.footer .warning');
                input.value = 'invalid';
                button.click();
                if (!input.classList.contains('is-invalid')) throw new Error('Missing email validation');
                input.value = 'chef-browser@example.com';
                button.click();
                for (let i = 0; i < 100 && button.textContent !== 'THANKS'; i++) {
                    await new Promise(resolve => setTimeout(resolve, 100));
                }
                if (button.textContent !== 'THANKS' || !input.readOnly) {
                    throw new Error('Newsletter interaction failed: ' + warning.textContent);
                }
                console.log('test successful'); // Required by Odoo's browser_js test runner.
            })();
            """,
            ready="Boolean(document.querySelector('input[name=\"date\"]')?.min)",
            timeout=60,
        )
