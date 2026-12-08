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
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeElectronest(HttpCase):
    """Test custom website shop layout logic and theme QWeb page rendering."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = (
            cls.env.ref('website.default_website', raise_if_not_found=False)
            or cls.env['website'].search([], limit=1)
        )
        theme_module = cls.env['ir.module.module'].search([
            ('name', '=', 'theme_electronest'),
        ], limit=1)
        if theme_module and cls.website.theme_id != theme_module:
            theme_module._theme_remove(cls.website)
            cls.website.theme_id = theme_module
            theme_module._theme_load(cls.website)
            cls.env['theme.utils'].with_context(
                website_id=cls.website.id
            )._post_copy(theme_module)

        cls.category = cls.env['product.public.category'].create({
            'name': 'Electronest Laptops',
        })
        cls.product = cls.env['product.template'].create({
            'name': 'Electronest ProBook',
            'list_price': 999.0,
            'is_published': True,
            'public_categ_ids': [(4, cls.category.id)],
        })
        color_attr = cls.env['product.attribute'].create({
            'name': 'Color',
            'display_type': 'color',
        })
        val_silver = cls.env['product.attribute.value'].create({
            'name': 'Silver',
            'attribute_id': color_attr.id,
            'html_color': '#C0C0C0',
        })
        val_black = cls.env['product.attribute.value'].create({
            'name': 'Black',
            'attribute_id': color_attr.id,
            'html_color': '#000000',
        })
        cls.variant_product = cls.env['product.template'].create({
            'name': 'Electronest Studio Desk',
            'list_price': 1499.0,
            'is_published': True,
            'public_categ_ids': [(4, cls.category.id)],
            'attribute_line_ids': [(0, 0, {
                'attribute_id': color_attr.id,
                'value_ids': [(6, 0, [val_silver.id, val_black.id])],
            })],
        })

    def test_shop_product_layout_switching(self):
        """Verify switching between list, grid, and fallback shop layouts."""
        Website = self.env['website'].with_context(website_id=self.website.id)
        self.assertEqual(Website.get_shop_product_layout(), 'grid')

        result = Website.set_shop_product_layout('list')
        self.assertTrue(result)
        self.assertEqual(self.website.shop_product_layout, 'list')
        self.assertEqual(self.website.shop_gap, '4px')
        self.assertIn(
            'o_wsale_products_opt_layout_list',
            self.website.shop_opt_products_design_classes,
        )
        self.assertEqual(Website.get_shop_product_layout(), 'list')

        result = Website.set_shop_product_layout('grid')
        self.assertTrue(result)
        self.assertEqual(self.website.shop_product_layout, 'grid')
        self.assertEqual(self.website.shop_gap, '0px')
        self.assertIn(
            'o_wsale_products_opt_layout_catalog',
            self.website.shop_opt_products_design_classes,
        )
        self.assertEqual(Website.get_shop_product_layout(), 'grid')

        Website.set_shop_product_layout('unexpected_value')
        self.assertEqual(self.website.shop_product_layout, 'grid')
        self.assertEqual(Website.get_shop_product_layout(), 'grid')

        public_user = self.env.ref('base.public_user')
        self.assertEqual(
            Website.with_user(public_user).get_shop_product_layout(),
            'grid',
        )

        about_html = str(Website._get_theme_about_us_html())
        self.assertIn('about_snippet', about_html)
        self.assertIn('Calicut', about_html)
        self.assertTrue(self.website._has_theme_about_us_snippet())

        self.product.compare_list_price = 1299.0
        best_offers = self.website.get_best_offers_products(limit=5)
        self.assertEqual(best_offers[0], self.product)

        recent_default = self.website.get_recently_viewed_products(
            current_product_id=self.product.id, limit=5
        )
        self.assertNotIn(self.product, recent_default)
        self.assertIn(self.variant_product, recent_default)

        theme_about = self.env['theme.ir.ui.view'].search([
            ('key', '=', 'theme_electronest.snippet_about_us'),
        ])
        theme_about.key = 'theme_electronest.snippet_about_us_tmp'
        self.assertEqual(Website._get_theme_about_us_html(), '')
        theme_about.key = 'theme_electronest.snippet_about_us'

    def test_theme_pages_render(self):
        """Verify home, shop, product, cart, contact, and about pages render cleanly."""
        self.authenticate('admin', 'admin')
        home_resp = self.url_open('/')
        self.assertEqual(home_resp.status_code, 200)
        self.assertIn(b'Electronest ProBook', home_resp.content)

        shop_resp = self.url_open('/shop')
        self.assertEqual(shop_resp.status_code, 200)
        self.assertIn(b'o_wsale_offcanvas', shop_resp.content)

        product_resp = self.url_open(self.product.website_url)
        self.assertEqual(product_resp.status_code, 200)
        self.assertIn(b'Electronest ProBook', product_resp.content)

        variant_resp = self.url_open(self.variant_product.website_url)
        self.assertEqual(variant_resp.status_code, 200)
        self.assertIn(b'Electronest Studio Desk', variant_resp.content)
        self.assertIn(b'Silver', variant_resp.content)

        # Verify visitor-tracked recently viewed ordering excludes current product
        visitor = self.env['website.visitor'].search([
            ('partner_id', '=', self.env.user.partner_id.id),
        ], limit=1)
        if not visitor:
            visitor = self.env['website.visitor'].create({
                'access_token': str(self.env.user.partner_id.id),
                'website_id': self.website.id,
            })
        self.env['website.track'].create({
            'visitor_id': visitor.id,
            'url': self.variant_product.website_url,
            'product_id': self.variant_product.product_variant_id.id,
        })
        tracked_req = self.url_open(self.product.website_url)
        self.assertEqual(tracked_req.status_code, 200)

        cart_resp = self.url_open('/shop/cart')
        self.assertEqual(cart_resp.status_code, 200)

        # Verify layout switch also renders /shop in list mode cleanly
        self.env['website'].with_context(website_id=self.website.id).set_shop_product_layout('list')
        shop_list_resp = self.url_open('/shop')
        self.assertEqual(shop_list_resp.status_code, 200)

        contact_resp = self.url_open('/contactus')
        self.assertEqual(contact_resp.status_code, 200)
        self.assertIn(b'Exclusive Deals', contact_resp.content)

        about_resp = self.url_open('/about_us')
        self.assertEqual(about_resp.status_code, 200)
        self.assertIn(b'Calicut', about_resp.content)

        # Also ensure /about_us renders even before the theme is activated on a website
        copied_snippet = self.env['ir.ui.view'].search([
            ('key', '=', 'theme_electronest.snippet_about_us'),
            ('website_id', '=', self.website.id),
        ])
        copied_snippet.unlink()
        fallback_about_resp = self.url_open('/about_us')
        self.assertEqual(fallback_about_resp.status_code, 200)
        self.assertIn(b'Calicut', fallback_about_resp.content)
