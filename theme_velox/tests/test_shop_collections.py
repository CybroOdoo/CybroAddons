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

"""Regression tests for Velox shop collection helpers."""

import json
from datetime import date, timedelta
from types import SimpleNamespace
# pylint: disable=import-error,no-name-in-module,protected-access

from odoo import fields
from odoo.addons.website.controllers.main import QueryURL
from odoo.addons.website_sale.tests.common import WebsiteSaleCommon
from odoo.addons.theme_velox.controllers.theme_velox import VeloxWebsiteSale
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestVeloxShopCollections(WebsiteSaleCommon):
    """Regression coverage for the custom collection controller helpers."""

    @classmethod
    def setUpClass(cls):  # pylint: disable=invalid-name
        """Create shared website and product fixtures."""
        super().setUpClass()
        cls.controller = VeloxWebsiteSale()

    def _sale_order(self, product, quantity, state='sale', order_date=None):
        """Create an order with one product line."""
        order = self.env['sale.order'].sudo().create({
            'partner_id': self.partner.id,
            'website_id': self.website.id,
            'date_order': fields.Datetime.to_datetime(order_date or fields.Datetime.now()),
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': quantity,
                'price_unit': product.list_price,
            })],
        })
        if state == 'sale':
            order.action_confirm()
        if order_date:
            order.date_order = fields.Datetime.to_datetime(order_date)
        return order

    def test_trending_products_require_more_than_threshold_sold(self):
        """Exclude sales equal to the threshold and include higher sales."""
        exact_threshold = self._sale_order(self.product, 5)
        trending = self._sale_order(self.service_product, 6)

        template_ids = self.website._velox_trending_template_ids(min_qty=5)

        self.assertNotIn(exact_threshold.order_line.product_id.product_tmpl_id.id, template_ids)
        self.assertIn(trending.order_line.product_id.product_tmpl_id.id, template_ids)

    def test_trending_products_ignore_draft_orders_and_previous_month(self):
        """Only count confirmed orders placed in the current month."""
        today = date.today()
        previous_month = today.replace(day=1) - timedelta(days=1)
        old_date = previous_month.replace(day=15)

        draft = self._sale_order(self.product, 20, state='draft')
        old_sale = self._sale_order(self.service_product, 20, order_date=old_date)

        template_ids = self.website._velox_trending_template_ids(min_qty=5)

        self.assertNotIn(draft.order_line.product_id.product_tmpl_id.id, template_ids)
        self.assertNotIn(old_sale.order_line.product_id.product_tmpl_id.id, template_ids)

    def test_trending_products_ignore_other_websites(self):
        """Orders from another storefront must not affect this website's ranking."""
        other_website = self.website.sudo().copy({'name': 'Other Velox Store'})
        other_order = self._sale_order(self.product, 20)
        other_order.website_id = other_website
        template_ids = self.website._velox_trending_template_ids()
        self.assertNotIn(self.product.product_tmpl_id.id, template_ids)

    def test_filtered_response_rebuilds_pagination_and_prices(self):
        """Collection pagination must expose only the filtered page and its prices."""
        products = self.product.product_tmpl_id | self.service_product.product_tmpl_id
        attribute = self.env['product.attribute'].sudo().create({
            'name': 'Velox Fit',
            'create_variant': 'no_variant',
            'visibility': 'visible',
        })
        value = self.env['product.attribute.value'].sudo().create({
            'name': 'Regular',
            'attribute_id': attribute.id,
        })
        products[1].sudo().attribute_line_ids.create({
            'product_tmpl_id': products[1].id,
            'attribute_id': attribute.id,
            'value_ids': [fields.Command.set(value.ids)],
        })
        response = SimpleNamespace(qcontext={'ppg': 1, 'ppr': 4, 'keep': QueryURL('/shop')})
        with self.mock_request(website=self.website):
            result = self.controller._velox_build_filtered_response(
                response, products, '/shop/trending', 2, {'search': 'gear'}
            )
            context = result.qcontext
            self.assertEqual(context['products'], products[1:2])
            self.assertEqual(context['search_count'], 2)
            self.assertEqual(context['shop_path'], '/shop/trending')
            self.assertEqual(context['keep'].path, '/shop/trending')
            self.assertIn('price_reduce', context['get_product_prices'](products[1]))
            self.assertEqual(context['pager']['offset'], 1)
            self.assertIn(attribute, context['attributes'])
            self.assertEqual(context['pavs_per_attribute'][attribute], value)


@tagged('post_install', '-at_install')
class TestVeloxPublicPages(HttpCase):
    """Render the actual storefront to catch template and route failures."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env.ref('website.default_website', raise_if_not_found=False) or cls.env['website'].search([], limit=1)
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_velox')])
        website.theme_id = theme
        theme._theme_load(website)
        cls.storefront_product = cls.env['product.template'].create({
            'name': 'Velox Test Shoe',
            'sale_ok': True,
            'is_published': True,
            'website_id': website.id,
            'list_price': 95,
            'website_ribbon_id': cls.env.ref('website_sale.new_ribbon').id,
        })

    def test_public_storefront_pages(self):
        for path in ('/', '/shop', '/shop/sale', '/shop/new-release', '/shop/trending', self.storefront_product.website_url):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn('velox-newsletter-form', response.text)

    def test_homepage_quick_add_updates_cart(self):
        """A homepage card can add a simple product without leaving the page."""
        product_id = self.storefront_product.id
        self.browser_js('/', f"""
            (async () => {{
                const button = document.querySelector(
                    '.velox-card [data-velox-cart][data-product-template-id="{product_id}"]'
                );
                if (!button) {{
                    throw new Error('The Velox product card has no quick-add button');
                }}
                button.click();
                for (let attempt = 0; attempt < 100; attempt++) {{
                    const badge = document.querySelector('.velox-cart-quantity');
                    if (badge?.textContent.trim() === '1' && !badge.classList.contains('d-none')) {{
                        console.info('test successful');
                        return;
                    }}
                    await new Promise(resolve => setTimeout(resolve, 100));
                }}
                throw new Error('Quick add did not update the cart badge');
            }})();
        """, ready="document.body.getAttribute('is-ready') === 'true'")

    def test_gender_links_filter_shop(self):
        gender = self.env.ref('theme_velox.velox_gender_attribute')
        men = self.env.ref('theme_velox.velox_gender_value_men')
        women = self.env.ref('theme_velox.velox_gender_value_women')
        self.storefront_product.attribute_line_ids.create({
            'product_tmpl_id': self.storefront_product.id,
            'attribute_id': gender.id,
            'value_ids': [fields.Command.set(men.ids)],
        })
        slug = self.env['ir.http']._slug
        homepage = self.url_open('/').text
        for value, matches_product in ((men, True), (women, False)):
            path = f'/shop?{slug(gender)}={slug(value)}'
            with self.subTest(path=path):
                self.assertIn(f'href="{path}"', homepage)
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.storefront_product.name in response.text, matches_product)

    def test_newsletter_subscription(self):
        """The list configured in the footer accepts subscriptions via Odoo's endpoint."""
        mailing_list = self.env.ref('theme_velox.velox_newsletter_list')
        response = self.url_open(
            '/website_mass_mailing/subscribe',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
                'list_id': mailing_list.id,
                'value': 'velox-review@example.com',
                'subscription_type': 'email',
            }}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result']['toast_type'], 'success')
        self.assertTrue(self.env['mailing.subscription'].search_count([
            ('list_id', '=', mailing_list.id),
            ('contact_id.email', '=', 'velox-review@example.com'),
            ('opt_out', '=', False),
        ]))
