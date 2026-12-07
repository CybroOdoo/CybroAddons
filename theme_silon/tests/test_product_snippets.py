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
from datetime import timedelta

from lxml import html

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestSilonProductSnippets(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_silon')])
        cls.website.theme_id = theme
        theme.with_context(apply_new_theme=True)._theme_load(cls.website)
        cls.website.domain = cls.base_url()
        cls.products = cls.env['product.template'].create([
            {
                'name': f'Silon Regression {name}',
                'list_price': price,
                'is_published': published,
                'website_id': cls.website.id,
                'taxes_id': [Command.clear()],
                'qty_sold': 17,
                'views': 17,
            }
            for name, price, published in [
                ('Alpha', 100, True), ('Beta', 50, True), ('Hidden', 25, False),
            ]
        ])
        cls.other_website = cls.env['website'].create({
            'name': 'Silon Regression Other', 'domain': 'https://silon-test.invalid',
        })
        cls.foreign_product = cls.env['product.template'].create({
            'name': 'Silon Regression Foreign', 'list_price': 999,
            'is_published': True, 'website_id': cls.other_website.id,
        })
        cls.configuration = cls.env.ref('theme_silon.silon_configuration_data')
        cls.configuration.featured_product_ids = (
            cls.products | cls.foreign_product
        ).product_variant_id
        partner = cls.env['res.partner'].create({'name': 'Silon Regression Customer'})
        for product, quantity, website, age in [
            (cls.products[0], 5, cls.website, 0),
            (cls.products[1], 2, cls.website, 0),
            (cls.products[2], 99, cls.website, 0),
            (cls.foreign_product, 100, cls.other_website, 0),
            (cls.products[1], 50, cls.website, 9),
        ]:
            cls.env['sale.order'].create({
                'partner_id': partner.id,
                'website_id': website.id,
                'state': 'sale',
                'date_order': fields.Datetime.now() - timedelta(days=age),
                'order_line': [Command.create({
                    'product_id': product.product_variant_id.id,
                    'product_uom_qty': quantity,
                    'price_unit': product.list_price,
                })],
            })
        visitor = cls.env['website.visitor'].create({
            'access_token': 'b' * 32, 'website_id': cls.website.id,
        })
        for product, count in [(cls.products[0], 2), (cls.products[1], 5)]:
            cls.env['website.track'].create([
                {'visitor_id': visitor.id, 'product_id': product.product_variant_id.id}
                for _ in range(count)
            ])

    def _snippet_text(self, route):
        content = self.make_jsonrpc_request(route)
        self.assertIsInstance(content, str)
        text = html.fromstring(content).text_content()
        self.assertNotIn(self.products[2].name, text)
        self.assertNotIn(self.foreign_product.name, text)
        return text

    def test_featured_public_visibility_and_output(self):
        text = self._snippet_text('/get_featured_product')
        self.assertIn(self.products[0].name, text)
        self.assertIn(self.products[1].name, text)
        self.assertIn('100.00', text)
        self.assertIn('50.00', text)

    def test_rankings_are_scoped_and_do_not_write_products(self):
        popular = self._snippet_text('/get_popular_product')
        trending = self._snippet_text('/get_trending_product')
        self.assertLess(popular.index(self.products[0].name), popular.index(self.products[1].name))
        self.assertLess(trending.index(self.products[1].name), trending.index(self.products[0].name))
        self.products.invalidate_recordset(['qty_sold', 'views'])
        self.assertEqual(self.products.mapped('qty_sold'), [17, 17, 17])
        self.assertEqual(self.products.mapped('views'), [17, 17, 17])

    def test_empty_featured_configuration(self):
        self.configuration.featured_product_ids = [Command.clear()]
        content = self.make_jsonrpc_request('/get_featured_product')
        self.assertIn('Configure featured products', content)
        # Returned content must not recursively start the Featured interaction.
        self.assertFalse(html.fromstring(content).xpath("//*[contains(concat(' ', normalize-space(@class), ' '), ' featured ')]"))

    def test_theme_header_configuration(self):
        website = self.website.with_context(website_id=self.website.id)
        self.assertFalse(website.is_view_active('website.placeholder_header_call_to_action'))
        self.assertTrue(website.is_view_active('website.template_header_default_align_center'))

    def test_storefront_pages_and_styles(self):
        stylesheets = set()
        for url in ('/', '/shop', self.products[0].website_url, '/shop/cart', '/contactus', '/shop?debug=assets'):
            with self.subTest(url=url):
                response = self.url_open(url, timeout=60)
                response.raise_for_status()
                page = html.fromstring(response.content)
                self.assertTrue(page.xpath('//*[@data-icon="oi_facebook"]'))
                stylesheets.update(page.xpath(
                    '//link[@rel="stylesheet" and contains(@href, "/web/assets/")]/@href'
                ))

        self.assertTrue(stylesheets)
        for stylesheet in sorted(stylesheets):
            with self.subTest(stylesheet=stylesheet):
                response = self.url_open(stylesheet, timeout=60)
                response.raise_for_status()
                self.assertNotIn('css_error_message', response.text)

    def test_configuration_permissions(self):
        editor = new_test_user(
            self.env, login='silon_editor', groups='website.group_website_designer',
        )
        employee = new_test_user(self.env, login='silon_employee')
        configuration = self.configuration.with_user(editor)
        configuration.write({'featured_product_ids': [Command.clear()]})
        self.assertFalse(configuration.featured_product_ids)
        with self.assertRaises(AccessError):
            configuration.unlink()
        with self.assertRaises(AccessError):
            self.configuration.with_user(employee).write({'name': 'Unauthorized change'})
