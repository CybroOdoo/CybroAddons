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
"""Tests for stock.warehouse and stock.location disposal location management."""
from odoo.tests.common import TransactionCase


class TestStockWarehouse(TransactionCase):
    """Test suite for warehouse disposal location auto-creation."""

    def test_warehouse_creates_dispose_location(self):
        """Verify creating a warehouse automatically creates and links a disposal location."""
        wh = self.env['stock.warehouse'].create({
            'name': 'Test Pharma Dist WH',
            'code': 'TPDW',
        })
        self.assertTrue(wh.dispose_location_id)
        self.assertTrue(wh.dispose_location_id.is_dispose_location)
        self.assertEqual(wh.dispose_location_id.usage, 'internal')
        self.assertEqual(wh._get_or_create_dispose_location(), wh.dispose_location_id)

