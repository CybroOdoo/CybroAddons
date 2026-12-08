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

from odoo.tests import tagged

from .common import DivaCommon


@tagged('post_install', '-at_install', 'theme_diva')
class TestPopularProducts(DivaCommon):

    def _make(self, products, name='Popular'):
        return self.env['popular.products'].create({
            'name': name, 'product_ids': [(6, 0, products.ids)]})

    def test_default_active(self):
        rec = self._make(self.env['product.template'])
        self.assertTrue(rec.active)

    def test_manual_variants_counted(self):
        rec = self._make(self.product_pub | self.product_pub2)
        manual = (self.product_pub | self.product_pub2).product_variant_ids
        self.assertGreaterEqual(rec.product_count, len(manual))
        self.assertTrue(manual <= rec.get_popular_product_variants())

    def test_unpublished_manual_excluded(self):
        # Odoo 20 enforces the field domain on link: publish, link, unpublish
        self.product_unpub.is_published = True
        rec = self._make(self.product_pub | self.product_unpub)
        self.product_unpub.is_published = False
        variants = rec.get_popular_product_variants()
        self.assertIn(self.product_pub.product_variant_id, variants)
        self.assertNotIn(self.product_unpub.product_variant_id, variants)

    def test_auto_popular_included(self):
        self.product_pub2.is_popular = True
        rec = self._make(self.product_pub)
        self.assertIn(self.product_pub2.product_variant_id,
                      rec.get_popular_product_variants())

    def test_auto_popular_unpublished_excluded(self):
        self.product_unpub.is_popular = True
        rec = self._make(self.product_pub)
        self.assertNotIn(self.product_unpub.product_variant_id,
                         rec.get_popular_product_variants())

    def test_no_duplicates_when_manual_and_auto(self):
        self.product_pub.is_popular = True
        rec = self._make(self.product_pub)
        variants = rec.get_popular_product_variants()
        self.assertEqual(len(variants), len(set(variants.ids)))

    def test_result_limited_to_product_count(self):
        rec = self._make(self.product_pub | self.product_pub2)
        self.assertLessEqual(len(rec.get_popular_product_variants()),
                             rec.product_count)

    def test_count_recomputes_when_products_change(self):
        rec = self._make(self.product_pub)
        before = rec.product_count
        rec.product_ids = [(4, self.product_pub2.id)]
        self.assertEqual(rec.product_count, before + 1)

    def test_get_variants_requires_single_record(self):
        recs = self._make(self.product_pub, 'A') | self._make(self.product_pub2, 'B')
        with self.assertRaises(ValueError):
            recs.get_popular_product_variants()
