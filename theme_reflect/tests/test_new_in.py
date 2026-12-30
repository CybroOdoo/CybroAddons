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

from lxml import html

from odoo.tests import tagged

from .common import ReflectCommon


@tagged('post_install', '-at_install')
class TestNewInPage(ReflectCommon):

    def _listed_ids(self, url='/shop/new'):
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.content)
        return [
            int(value) for value in tree.xpath(
                "//button[contains(@class, 'reflect-newin-add-cart')]"
                "/@data-product-template-id")
        ]

    def test_only_published_saleable_products(self):
        visible = self._create_product('Reflect Visible')
        self._create_product('Reflect Unpublished', is_published=False)
        self._create_product('Reflect Not Saleable', sale_ok=False)
        self.assertEqual(self._listed_ids(), [visible.id])

    def test_newest_first_and_limited_to_15(self):
        products = [self._create_product('Reflect %02d' % i) for i in range(17)]
        expected = [product.id for product in reversed(products)][:15]
        self.assertEqual(self._listed_ids(), expected)

    def test_paged_url(self):
        product = self._create_product('Reflect Paged')
        self.assertEqual(self._listed_ids('/shop/new/page/2'), [product.id])

    def test_empty_page(self):
        self.assertEqual(self._listed_ids(), [])

    def test_wishlisted_product_is_highlighted(self):
        product = self._create_product('Reflect Loved')
        wish = self.env['product.wishlist'].sudo().create({
            'product_id': product.product_variant_id.id,
            'website_id': self.website.id,
            'price': product.list_price,
        })
        self.update_session(wishlist_ids=[wish.id])
        response = self.url_open('/shop/new')
        self.assertEqual(response.status_code, 200)
        self.assertIn('o_in_wishlist', response.text)
