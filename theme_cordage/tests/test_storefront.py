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

"""Regression tests for the Cordage storefront."""

# pylint: disable=import-error
import json

from lxml import html

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCordageStorefront(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env['website'].search([], limit=1)
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_cordage')])
        website.theme_id = theme
        theme._theme_load(website)
        cls.product = cls.env['product.template'].create({
            'name': 'Cordage Test Rope',
            'list_price': 30,
            'is_published': True,
            'website_id': website.id,
            'x_cordage_badge': 'Test Badge',
            'x_cordage_tags': '12 mm, Cotton',
        })

    def test_public_pages(self):
        """Render the theme on the public website, including its product card."""
        for path, marker in (
            ('/', 'Featured High-Strength Catalog'),
            ('/aboutus', 'About CORDAGE'),
            ('/industries', 'Industries We Serve'),
            ('/contactus', 'Get in touch'),
            ('/shop', 'Test Badge'),
            (self.product.website_url, self.product.name),
        ):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(marker, response.text)

    def test_header_shopping_icons(self):
        """Both quantity badges must be anchored to their shopping icons."""
        page = html.fromstring(self.url_open('/shop').content)
        for path, icon in (('cart', 'shopping_cart'), ('wishlist', 'favorite')):
            with self.subTest(path=path):
                self.assertTrue(page.xpath(
                    f'//header//a[@href="/shop/{path}"]/div[contains(@class, "position-relative")]'
                    f'[i[@data-icon="{icon}"] and sup[contains(@class, "position-absolute")]]'
                ))

    def test_homepage_respects_product_visibility(self):
        """Keep products from another website and drafts out of the carousel."""
        other_website = self.product.website_id.copy({'name': 'Other Cordage Website'})
        self.product.copy({'name': 'Other Website Rope', 'website_id': other_website.id, 'is_published': True})
        self.product.copy({'name': 'Draft Cordage Rope', 'is_published': False})

        response = self.url_open('/')

        self.assertEqual(response.status_code, 200)
        self.assertIn(self.product.name, response.text)
        self.assertNotIn('Other Website Rope', response.text)
        self.assertNotIn('Draft Cordage Rope', response.text)

    def test_trade_list_subscription(self):
        """The public footer form points to a list that accepts subscriptions."""
        mailing_list = self.env.ref('theme_cordage.cordage_trade_list')
        email = 'cordage-review@example.com'
        response = self.url_open(
            '/website_mass_mailing/subscribe',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
                'list_id': mailing_list.id,
                'value': email,
                'subscription_type': 'email',
            }}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result']['toast_type'], 'success')
        self.assertTrue(self.env['mailing.subscription'].search_count([
            ('list_id', '=', mailing_list.id),
            ('contact_id.email', '=', email),
            ('opt_out', '=', False),
        ]))

    def test_shop_respects_zero_price_sale_restriction(self):
        """Show the contact action for a product that cannot be sold online."""
        self.product.website_id.write({'prevent_sale': True, 'prevent_sale_for': 'zero_price'})
        self.product.list_price = 0

        response = self.url_open('/shop')
        self.assertEqual(response.status_code, 200)
        cards = html.fromstring(response.content).xpath(
            '//form[@role="article" and @aria-label=$name]', name=self.product.name,
        )
        self.assertEqual(len(cards), 1)
        self.assertFalse(cards[0].xpath('.//button[@name="add_to_cart"]'))
        self.assertTrue(cards[0].xpath('.//a[normalize-space()="Contact Us"]'))
