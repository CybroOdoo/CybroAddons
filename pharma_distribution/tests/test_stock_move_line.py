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
"""Tests for stock.move.line pharmaceutical manufacturing and expiry date fields."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class TestStockMoveLine(TransactionCase):
    """Test suite for StockMoveLine lot date computations."""

    def test_compute_pharma_lot_dates(self):
        """Verify lot_manufacture_date and lot_expiry_date compute from assigned lot_id."""
        product = self.env['product.product'].create({
            'name': 'Lot Tracked Medicine',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
        })
        today = fields.Date.today()
        lot = self.env['stock.lot'].create({
            'name': 'LOT-SML-001',
            'product_id': product.id,
            'manufacture_date': today - timedelta(days=10),
            'expiration_date': fields.Datetime.to_datetime(today + timedelta(days=180)),
        })
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        move_line = self.env['stock.move.line'].create({
            'product_id': product.id,
            'uom_id': product.uom_id.id,
            'company_id': self.env.company.id,
            'location_id': wh.lot_stock_id.id,
            'location_dest_id': wh.lot_stock_id.id,
            'lot_id': lot.id,
            'quantity': 1.0,
        })
        self.assertEqual(move_line.lot_manufacture_date, today - timedelta(days=10))
        self.assertEqual(move_line.lot_expiry_date, today + timedelta(days=180))

