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
"""Tests for stock.package and stock.package.type storage temperature controls."""
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestStockPackage(TransactionCase):
    """Test suite for package temperature controls and package type inheritance."""

    def test_package_type_and_package_storage_temperature(self):
        """Verify package inherits storage settings from package_type_id and validates ranges."""
        pack_type = self.env['stock.package.type'].create({
            'name': 'Cold Box 2-8C',
            'is_storage': True,
            'min_temperature': 2.0,
            'max_temperature': 8.0,
        })
        self.assertEqual(pack_type.storage_condition_display, 'Store 2–8°C')

        pkg = self.env['stock.package'].create({
            'name': 'PKG-TEST-001',
            'package_type_id': pack_type.id,
        })
        self.assertTrue(pkg.is_storage)
        self.assertEqual(pkg.storage_condition_display, 'Store 2–8°C')

        with self.assertRaises(ValidationError):
            pkg.write({'min_temperature': 12.0, 'max_temperature': 8.0})

