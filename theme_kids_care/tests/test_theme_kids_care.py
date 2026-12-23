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
import re
from lxml import html

from odoo.fields import Command
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeKidsCare(HttpCase):
    """Test suite for Theme Kids Care models, snippets, and storefront routes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = (
            cls.env.ref('website.default_website', raise_if_not_found=False)
            or cls.env['website'].search([], limit=1)
        )
        theme_module = cls.env['ir.module.module'].sudo().search(
            [('name', '=', 'theme_kids_care')], limit=1
        )
        if theme_module and cls.website.theme_id != theme_module:
            cls.website.sudo().theme_id = theme_module
            theme_module.with_context(load_all_views=True)._theme_load(cls.website)
        cls.categ_feeding = (
            cls.env.ref('theme_kids_care.product_category_baby_feeding', raise_if_not_found=False)
            or cls.env['product.category'].create({
                'name': 'BABY FEEDING',
                'is_kids_care_category': True,
            })
        )
        cls.categ_toys = (
            cls.env.ref('theme_kids_care.product_category_baby_toys', raise_if_not_found=False)
            or cls.env['product.category'].create({
                'name': 'BABY TOYS',
                'is_kids_care_category': True,
            })
        )
        cls.test_product = cls.env['product.template'].create({
            'name': 'Kids Care Test Bottle',
            'categ_id': cls.categ_feeding.id,
            'list_price': 25.0,
            'website_published': True,
            'is_published': True,
        })

    def test_01_product_category_sync_and_pricing(self):
        """Creating or updating a product syncs its public category and computes prices."""
        public_feeding = self.env['product.public.category'].search(
            [('name', '=ilike', 'BABY FEEDING')], limit=1
        )
        if public_feeding:
            self.assertIn(public_feeding, self.test_product.public_categ_ids)

        self.test_product.write({'categ_id': self.categ_toys.id})
        public_toys = self.env['product.public.category'].search(
            [('name', '=ilike', 'BABY TOYS')], limit=1
        )
        if public_toys:
            self.assertIn(public_toys, self.test_product.public_categ_ids)

        prices = self.test_product._kids_care_get_sales_prices(self.website)
        self.assertIn(self.test_product.id, prices)
        self.assertIn('price_reduce', prices[self.test_product.id])

    def test_02_snippets_registered_and_non_empty(self):
        """All 11 Kids Care snippets are under snippet_structure and render a root element."""
        designer = self.env['res.users'].sudo().create({
            'name': 'Kids Care Test Designer',
            'login': 'kids_care_test_designer',
            'password': 'kids_care_test_designer',
            'group_ids': [
                Command.link(self.env.ref('base.group_user').id),
                Command.link(self.env.ref('website.group_website_designer').id),
            ],
        })
        self.authenticate(designer.login, 'kids_care_test_designer')
        rendered = self.make_jsonrpc_request(
            '/web/dataset/call_kw/ir.ui.view/render_public_asset',
            {
                'model': 'ir.ui.view',
                'method': 'render_public_asset',
                'args': ['website.snippets', {}],
                'kwargs': {'context': {'website_id': self.website.id}},
            },
        )
        doc = html.fromstring(rendered)

        group_el = doc.xpath("//*[@data-o-snippet-group='kids_care']")
        self.assertTrue(group_el, "Kids Care snippet group should be registered in snippet_groups")

        expected_snippets = {
            'theme_kids_care.all_products_snippet',
            'theme_kids_care.blog_slider_snippet',
            'theme_kids_care.product_info_showcase_snippet',
            'theme_kids_care.product_offer_snippet',
            'theme_kids_care.product_partner_snippet',
            'theme_kids_care.product_spotlight_snippet',
            'theme_kids_care.product_testimonials_snippet',
            'theme_kids_care.best_sellers_snippet',
            'theme_kids_care.skincare_products_snippet',
            'theme_kids_care.toy_feature_left_snippet',
            'theme_kids_care.toy_feature_right_snippet',
        }
        structure_nodes = doc.xpath("//*[@data-o-group='kids_care']")
        found_snippets = set()
        for node in structure_nodes:
            children = node.getchildren()
            self.assertTrue(children, f"Snippet {node.get('name')} rendered empty content")
            found_snippets.add(children[0].get('data-snippet'))
        self.assertTrue(
            expected_snippets.issubset(found_snippets),
            f"Missing snippets in snippet_structure: {expected_snippets - found_snippets}",
        )

    def test_03_homepage_snippets_order(self):
        """Homepage renders all 9 configured snippets in the expected order."""
        res = self.url_open('/')
        self.assertEqual(res.status_code, 200)
        body = res.text
        ordered_snippets = [
            'theme_kids_care.product_spotlight_snippet',
            'theme_kids_care.product_info_showcase_snippet',
            'theme_kids_care.all_products_snippet',
            'theme_kids_care.best_sellers_snippet',
            'theme_kids_care.skincare_products_snippet',
            'theme_kids_care.product_testimonials_snippet',
            'theme_kids_care.blog_slider_snippet',
            'theme_kids_care.product_partner_snippet',
            'theme_kids_care.product_offer_snippet',
        ]
        positions = [body.find(f'data-snippet="{name}"') for name in ordered_snippets]
        for name, pos in zip(ordered_snippets, positions):
            self.assertNotEqual(pos, -1, f"Snippet {name} missing from homepage")
        self.assertEqual(positions, sorted(positions), "Homepage snippets are not in the expected order")

    def test_04_storefront_routes_and_sitemap(self):
        """Category redirects, special offers, search, and HTML sitemap respond cleanly."""
        for route in ('/shop/baby_tshirt', '/shop/baby_feeding', '/shop/baby_toys'):
            res = self.url_open(route, allow_redirects=False)
            self.assertIn(res.status_code, (301, 302, 303))

        offers = self.url_open('/special-offers')
        self.assertEqual(offers.status_code, 200)

        sitemap = self.url_open('/sitemap')
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn('Site Map', sitemap.text)
        self.assertIn('Shop Categories', sitemap.text)

        search_res = self.url_open('/website/search?search=Kids')
        self.assertEqual(search_res.status_code, 200)

    def test_05_shop_ppg_does_not_mutate_website(self):
        """Passing ?ppg=12 overrides page size for the request without writing to website.shop_ppg."""
        original_ppg = self.website.shop_ppg
        res = self.url_open('/shop?ppg=12')
        self.assertEqual(res.status_code, 200)
        self.website.invalidate_recordset(['shop_ppg'])
        self.assertEqual(self.website.shop_ppg, original_ppg)

    def test_06_cart_quantity_controls_and_order_comment(self):
        """Adding to cart renders -/+ controls with integer quantity and supports order comments."""
        shop_res = self.url_open('/shop')
        self.assertEqual(shop_res.status_code, 200)
        token_match = re.search(r'csrf_token:\s*"([^"]+)"', shop_res.text)
        self.assertTrue(token_match, "CSRF token should be present on /shop")

        variant = self.test_product.product_variant_id
        res = self.url_open(
            '/shop/cart/update/http',
            data={'product_id': variant.id, 'add_qty': 1, 'csrf_token': token_match.group(1)},
            allow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        doc = html.fromstring(res.text)
        self.assertTrue(doc.xpath("//div[contains(@class, 'css_quantity')]/button[@name='minus_button']"))
        self.assertTrue(doc.xpath("//div[contains(@class, 'css_quantity')]/button[@name='plus_button']"))
        qty_inputs = doc.xpath("//div[contains(@class, 'css_quantity')]/input[contains(@class, 'js_quantity')]")
        self.assertTrue(qty_inputs)
        self.assertEqual(qty_inputs[0].get('value'), '1')
        self.assertFalse(doc.xpath("//button[contains(@class, 'kids-design-cart-refresh')]"))

        comment_res = self.make_jsonrpc_request(
            '/theme_kids_care/order-comment',
            {'comment': 'Please gift wrap'},
        )
        self.assertTrue(comment_res.get('saved'))

    def test_07_wishlist_toggle(self):
        """Wishlist toggle adds and removes a product variant."""
        variant_id = self.test_product.product_variant_id.id
        added = self.make_jsonrpc_request('/shop/wishlist/toggle', {'product_id': variant_id})
        self.assertEqual(added.get('action'), 'added')
        self.assertIn(variant_id, added.get('product_ids', []))

        removed = self.make_jsonrpc_request('/shop/wishlist/toggle', {'product_id': variant_id})
        self.assertEqual(removed.get('action'), 'removed')
        self.assertNotIn(variant_id, removed.get('product_ids', []))
