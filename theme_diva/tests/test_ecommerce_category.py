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

from .common import DivaCommon, PNG_1X1


@tagged('post_install', '-at_install', 'theme_diva')
class TestEcommerceCategory(DivaCommon):

    def test_is_diva_product_default_false(self):
        cat = self.env['product.public.category'].create(
            {'name': 'Cat', 'category_image': PNG_1X1})
        self.assertFalse(cat.is_diva_product)
        self.assertTrue(cat.category_image)

    def test_is_diva_product_toggle(self):
        cat = self.env['product.public.category'].create(
            {'name': 'Cat', 'category_image': PNG_1X1,
             'is_diva_product': True})
        self.assertTrue(cat.is_diva_product)
