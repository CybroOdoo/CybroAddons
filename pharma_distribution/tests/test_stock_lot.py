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
"""Tests for stock.lot expiry detection and automated disposal transfers."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class TestStockLot(TransactionCase):
    """Test suite for StockLot expiry flags and disposal movement."""

    def test_expired_lot_moves_to_disposal(self):
        """Verify expired lot stock is moved to the warehouse disposal location."""
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        dispose_loc = wh._get_or_create_dispose_location()

        product = self.env['product.product'].create({
            'name': 'Expiring Pharma Vial',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'use_expiration_date': True,
        })
        past_dt = fields.Datetime.now() - timedelta(days=5)
        lot = self.env['stock.lot'].create({
            'name': 'LOT-EXP-001',
            'product_id': product.id,
            'expiration_date': past_dt,
        })
        self.env['stock.quant']._update_available_quantity(product, wh.lot_stock_id, 10.0, lot_id=lot)
        lot.action_move_to_disposal()

        dispose_qty = self.env['stock.quant']._get_available_quantity(product, dispose_loc, lot_id=lot)
        self.assertEqual(dispose_qty, 10.0)
        self.assertTrue(lot.is_expired)

