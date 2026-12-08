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
class TestProductFeatured(DivaCommon):

    def test_defaults(self):
        rec = self.env['product.featured'].create({'name': 'Test'})
        self.assertFalse(rec.website_published)
        self.assertEqual(rec.user_id, self.env.user)

    def test_default_featured_list_max_8(self):
        rec = self.env['product.featured'].create({'name': 'Test'})
        self.assertLessEqual(len(rec.featured_list_ids), 8)
        self.assertTrue(rec.featured_list_ids)  # products exist (setUp)

    def test_relation_links_product(self):
        feat = self.env['product.featured'].with_context(
            default_featured_list_ids=False).create({'name': 'Manual'})
        rel = self.env['product.featured.relation'].create({
            'product_id': self.product_pub.id, 'featured_rel_id': feat.id})
        self.assertEqual(rel.product_id, self.product_pub)
        self.assertIn(rel, feat.featured_list_ids)

    def test_publish_toggle(self):
        rec = self.env['product.featured'].create({'name': 'Test'})
        rec.website_published = True
        self.assertTrue(rec.website_published)

    def test_demo_data_record_loaded(self):
        rec = self.env.ref('theme_diva.featured_product')
        self.assertEqual(rec.name, 'Featured products')
        self.assertTrue(rec.website_published)
