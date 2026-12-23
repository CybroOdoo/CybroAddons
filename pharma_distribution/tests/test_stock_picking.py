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
"""Tests for stock.picking and stock.move storage grouping and CoA helpers."""
from odoo.tests.common import TransactionCase


class TestStockPicking(TransactionCase):
    """Test suite for StockPicking and StockMove pharmaceutical extensions."""

    def test_storage_condition_key_and_coa_count(self):
        """Verify _get_storage_condition_key and _compute_coa_records on pickings."""
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        partner = self.env['res.partner'].create({'name': 'Picking Test Partner'})
        product = self.env['product.product'].create({
            'name': 'Cold Picking Product',
            'type': 'consu',
            'is_storable': True,
            'is_storage': True,
            'min_temperature': 2.0,
            'max_temperature': 8.0,
        })
        picking = self.env['stock.picking'].create({
            'partner_id': partner.id,
            'picking_type_id': wh.out_type_id.id,
            'location_id': wh.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
        })
        move = self.env['stock.move'].create({
            'product_id': product.id,
            'uom_id': product.uom_id.id,
            'product_uom_qty': 1.0,
            'picking_id': picking.id,
            'location_id': wh.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
        })
        # The storage class temperature condition comes from the optional
        # pharma_cold_chain module.
        if 'storage_condition_display' in self.env['stock.storage.category']._fields:
            self.assertEqual(move._get_storage_condition_key(), 'Store 2–8°C')
        picking._compute_coa_records()
        self.assertEqual(picking.coa_count, 0)

