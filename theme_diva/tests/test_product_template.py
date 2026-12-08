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
class TestProductTemplate(DivaCommon):

    def test_is_popular_default_false(self):
        self.assertFalse(self.product_pub.is_popular)

    def test_popular_product_count_published_variant(self):
        self.assertEqual(self.product_pub.popular_product_count, 1)

    def test_popular_product_count_unpublished(self):
        self.assertEqual(self.product_unpub.popular_product_count, 0)

    def test_popular_product_count_recomputes_on_publish(self):
        self.product_unpub.is_published = True
        self.assertEqual(self.product_unpub.popular_product_count, 1)
        self.product_unpub.is_published = False
        self.assertEqual(self.product_unpub.popular_product_count, 0)

    def test_popular_product_count_ignores_archived_variant(self):
        self.product_pub.product_variant_ids.active = False
        self.assertEqual(self.product_pub.popular_product_count, 0)
