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


class TestStockMove(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestStockMove, cls).setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Test Product',
            'is_storable': True,
        })
        cls.serial_product = cls.env['product.product'].create({
            'name': 'Serial Test Product',
            'tracking': 'serial',
            'is_storable': True,
        })
        cls.location_src = cls.env.ref('stock.stock_location_stock')
        cls.location_dest = cls.env.ref('stock.stock_location_customers')
        cls.picking_type = cls.env.ref('stock.picking_type_out')

    def test_compute_done_quantity(self):
        """Test logic for computing done quantity via barcode"""
        move_barcode = self.env['stock.move'].create({
            'name': 'Test Move With Barcode',
            'product_id': self.product.id,
            'product_uom_qty': 10,
            'product_uom': self.product.uom_id.id,
            'location_id': self.location_src.id,
            'location_dest_id': self.location_dest.id,
            'with_barcode': True,
        })
        move_barcode.quantity = 4
        move_barcode._compute_done_quantity()
        self.assertEqual(move_barcode.done_quantity, 4)

        move_no_barcode = self.env['stock.move'].create({
            'name': 'Test Move No Barcode',
            'product_id': self.product.id,
            'product_uom_qty': 10,
            'product_uom': self.product.uom_id.id,
            'location_id': self.location_src.id,
            'location_dest_id': self.location_dest.id,
            'with_barcode': False,
        })
        move_no_barcode.quantity = 6
        move_no_barcode._compute_done_quantity()
        self.assertEqual(move_no_barcode.done_quantity, 0)

    def test_inverse_done_quantity(self):
        """Test inverse done quantity writing to quantity field"""
        move = self.env['stock.move'].create({
            'name': 'Test Move Inverse',
            'product_id': self.product.id,
            'product_uom_qty': 10,
            'product_uom': self.product.uom_id.id,
            'location_id': self.location_src.id,
            'location_dest_id': self.location_dest.id,
            'with_barcode': True,
        })
        move.done_quantity = 8
        self.assertEqual(move.quantity, 8)

    def test_generate_serial_numbers(self):
        """Test serial numbers generation logic via barcode move method"""
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.env.ref('stock.picking_type_in').id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.location_src.id,
        })
        move = self.env['stock.move'].create({
            'name': 'Test Move Generate SN',
            'product_id': self.serial_product.id,
            'product_uom_qty': 3,
            'product_uom': self.serial_product.uom_id.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'picking_id': picking.id,
        })
        move._action_confirm()
        res = move.generate_serial_numbers({'sn': 'SN_BC_001', 'count': 3})
        self.assertEqual(move.next_serial, 'SN_BC_001')
        self.assertEqual(len(move.move_line_ids), 3, "Three serial lines should be generated")
