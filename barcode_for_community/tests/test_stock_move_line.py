# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests.common import TransactionCase


class TestStockMoveLine(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestStockMoveLine, cls).setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Test Move Line Product',
            'type': 'consu',
            'is_storable': True,
        })
        cls.location_src = cls.env.ref('stock.stock_location_suppliers')
        cls.location_dest = cls.env.ref('stock.stock_location_stock')
        cls.picking_type = cls.env.ref('stock.picking_type_in')
        cls.picking = cls.env['stock.picking'].create({
            'picking_type_id': cls.picking_type.id,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
        })
        cls.move = cls.env['stock.move'].create({
            'name': 'Test Move',
            'product_id': cls.product.id,
            'product_uom_qty': 10,
            'product_uom': cls.product.uom_id.id,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
            'picking_id': cls.picking.id,
        })
        cls.move_line = cls.env['stock.move.line'].create({
            'move_id': cls.move.id,
            'product_id': cls.product.id,
            'quantity': 5,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
            'lot_serial_name': 'LOT123',
            'is_barcode_scanned': True,
        })

    def test_batch_read(self):
        """Testing batch read capability on stock move lines"""
        res = self.move_line.batch_read(['id', 'quantity'])
        self.assertIsInstance(res, list)
        self.assertTrue(len(res) > 0)
        self.assertIn('move_id', res[0])
