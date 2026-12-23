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
"""Tests for stock.storage.category pharmaceutical temperature defaults."""
from odoo.tests.common import TransactionCase


class TestStockStorageCategory(TransactionCase):
    """Test suite for StockStorageCategory._apply_default_pharma_temp_ranges."""

    def test_apply_default_pharma_temp_ranges(self):
        """Verify _apply_default_pharma_temp_ranges executes cleanly."""
        StorageCategory = self.env['stock.storage.category']
        StorageCategory._apply_default_pharma_temp_ranges()
        ambient = self.env.ref('pharma_distribution.storage_category_ambient', raise_if_not_found=False)
        if ambient and 'pharma_temp_min' in StorageCategory._fields:
            self.assertEqual(ambient.pharma_temp_min, 15.0)
            self.assertEqual(ambient.pharma_temp_max, 25.0)

