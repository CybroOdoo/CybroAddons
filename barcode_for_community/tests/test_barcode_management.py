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


class TestBarcodeManagement(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestBarcodeManagement, cls).setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.model = cls.env['barcode.management']

        cls.product = cls.env['product.product'].create({
            'name': 'Barcode Test Product',
            'barcode': 'PROD_TEST_123',
            'is_storable': True,
        })
        cls.lot_product = cls.env['product.product'].create({
            'name': 'Lot Test Product',
            'barcode': 'LOT_PROD_123',
            'tracking': 'lot',
            'is_storable': True,
        })
        cls.location_src = cls.env.ref('stock.stock_location_stock')
        cls.location_dest = cls.env.ref('stock.stock_location_customers')
        cls.picking_type = cls.env.ref('stock.picking_type_out')
        cls.picking_type.write({
            'use_create_lots': True,
            'use_existing_lots': True,
        })

        cls.picking = cls.env['stock.picking'].create({
            'picking_type_id': cls.picking_type.id,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
            'with_barcode': True,
        })

    def test_return_barcode_models(self):
        """Test that barcode models are correctly returned based on user rights"""
        models = self.model.return_barcode_models()
        self.assertIsInstance(models, dict, "Should return a dictionary of models")
        self.assertIn('product.product', models)
        self.assertIn('stock.picking', models)

    def test_search_barcode_in_models(self):
        """Test searching barcodes across specified models without mock"""
        # Test valid product barcode
        result = self.model.search_barcode_in_models('PROD_TEST_123', self.picking.id)
        self.assertFalse(result.get('is_error'))
        self.assertEqual(result.get('res_model'), 'product.product')
        self.assertEqual(result.get('barcode'), 'PROD_TEST_123')
        self.assertTrue(len(result.get('data', [])) > 0)
        self.assertEqual(result['data'][0]['id'], self.product.id)

        # Test non-existent barcode
        result_err = self.model.search_barcode_in_models('UNKNOWN_BARCODE_XYZ', self.picking.id)
        self.assertTrue(result_err.get('is_error'))
        self.assertIsNone(result_err.get('res_model'))

    def test_add_stock_move_line(self):
        """Test adding and incrementing stock move lines via barcode scanning"""
        # Scan product to add move line
        self.model.add_stock_move_line(
            self.picking.id,
            res_model='product.product',
            data=[{'id': self.product.id}],
            barcode=self.product.barcode,
        )
        lines = self.picking.move_line_ids.filtered(lambda l: l.product_id == self.product)
        self.assertEqual(len(lines), 1, "Should create one stock move line")
        self.assertEqual(lines.quantity, 1, "Initial scanned quantity should be 1")
        self.assertTrue(lines.is_barcode_scanned, "Line should be marked as scanned by barcode")

        # Scan the same product again to increment quantity
        self.model.add_stock_move_line(
            self.picking.id,
            res_model='product.product',
            data=[{'id': self.product.id}],
            barcode=self.product.barcode,
        )
        self.assertEqual(lines.quantity, 2, "Quantity should increment to 2 on rescan")

    def test_add_stock_location(self):
        """Test assigning stock locations to scanned move lines"""
        # Ensure a scanned move line exists without location set by barcode
        self.model.add_stock_move_line(
            self.picking.id,
            res_model='product.product',
            data=[{'id': self.product.id}],
            barcode=self.product.barcode,
        )
        line = self.picking.move_line_ids.filtered(lambda l: l.product_id == self.product)[0]
        self.assertFalse(line.had_location_by_barcode)

        new_loc = self.env['stock.location'].create({
            'name': 'Specific Sub Location',
            'usage': 'internal',
            'location_id': self.location_src.id,
        })

        # Apply source location for outgoing picking
        self.model.add_stock_location(
            self.picking.id,
            picking_type='outgoing',
            data=[{'id': new_loc.id}],
            res_model='stock.location',
        )
        self.assertEqual(line.location_id.id, new_loc.id)
        self.assertTrue(line.had_location_by_barcode)

    def test_assign_barcode_move_line(self):
        """Test assigning a lot/serial number to a move line"""
        # Add a move line for the lot-tracked product
        self.model.add_stock_move_line(
            self.picking.id,
            res_model='product.product',
            data=[{'id': self.lot_product.id}],
            barcode=self.lot_product.barcode,
        )
        # Assign lot barcode
        self.model.assign_barcode_move_line(
            self.picking.id,
            self.lot_product.id,
            barcode='LOT_AUTO_999',
            res_model='stock.lot',
        )
        created_lot = self.env['stock.lot'].search([
            ('name', '=', 'LOT_AUTO_999'),
            ('product_id', '=', self.lot_product.id),
        ], limit=1)
        self.assertTrue(created_lot, "Should create and assign the new lot")
        lot_line = self.picking.move_line_ids.filtered(lambda l: l.product_id == self.lot_product)
        self.assertEqual(lot_line.lot_id.id, created_lot.id)

    def test_action_remove_move_line(self):
        """Test removing a move line via barcode management"""
        self.model.add_stock_move_line(
            self.picking.id,
            res_model='product.product',
            data=[{'id': self.product.id}],
            barcode=self.product.barcode,
        )
        line = self.picking.move_line_ids.filtered(lambda l: l.product_id == self.product)[0]
        line_id = line.id
        self.model.action_remove_move_line(self.picking.id, line_id, 'stock.move.line')
        self.assertFalse(self.env['stock.move.line'].browse(line_id).exists(), "Line should be unlinked")
