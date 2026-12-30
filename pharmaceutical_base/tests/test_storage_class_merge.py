# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.pharmaceutical_base.models import stock_storage_category


@tagged('post_install', '-at_install')
class TestStorageClassMerge(TransactionCase):
    """Duplicate standard classes are merged into one record."""

    def _class_with_xmlid(self, name, xmlid):
        category = self.env['stock.storage.category'].create({'name': name})
        module, code = xmlid.split('.')
        self.env['ir.model.data'].create({
            'module': module, 'name': code,
            'model': 'stock.storage.category', 'res_id': category.id,
        })
        return category

    def test_duplicate_class_is_merged(self):
        keep = self._class_with_xmlid('Cold A', 'pharma_test.class_keep')
        dup = self._class_with_xmlid('Cold B', 'pharma_test.class_dup')
        stock = self.env.ref('stock.stock_location_stock')
        location = self.env['stock.location'].create({
            'name': 'Cold room', 'location_id': stock.id, 'usage': 'internal',
            'storage_category_id': dup.id,
        })
        capacity = self.env['stock.storage.category.capacity'].create({
            'storage_category_id': dup.id,
            'product_id': self.env['product.product'].create({'name': 'Vial'}).id,
            'quantity': 5,
        })
        pairs = (('pharma_test.class_keep', 'pharma_test.class_dup'),)
        with patch.object(stock_storage_category, 'DUPLICATE_STANDARD_CLASSES', pairs):
            merged = self.env['stock.storage.category']._pharma_merge_duplicate_classes()

        self.assertEqual(merged, [dup.id])
        self.assertFalse(dup.exists())
        self.assertEqual(location.storage_category_id, keep)
        self.assertEqual(capacity.storage_category_id, keep)
        # The removed record's external ID now finds the kept one.
        self.assertEqual(self.env.ref('pharma_test.class_dup'), keep)

    def test_nothing_to_merge(self):
        keep = self._class_with_xmlid('Cold A', 'pharma_test.class_keep')
        pairs = (('pharma_test.class_keep', 'pharma_test.class_missing'),)
        with patch.object(stock_storage_category, 'DUPLICATE_STANDARD_CLASSES', pairs):
            merged = self.env['stock.storage.category']._pharma_merge_duplicate_classes()
        self.assertEqual(merged, [])
        self.assertTrue(keep.exists())

