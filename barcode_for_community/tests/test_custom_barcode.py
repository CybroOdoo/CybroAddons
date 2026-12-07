# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCustomBarcode(HttpCase):
    """Exercise the JSON-RPC routes of the barcode controller."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stock_loc = cls.env.ref('stock.stock_location_stock')
        cls.cust_loc = cls.env.ref('stock.stock_location_customers')
        cls.picking_type_out = cls.env.ref('stock.picking_type_out')
        cls.picking_type_internal = cls.env.ref('stock.picking_type_internal')
        cls.product = cls.env['product.product'].create({
            'name': 'Controller Barcode Product',
            'type': 'consu',
            'is_storable': True,
            'barcode': 'CTRL_PROD_001',
        })
        cls.location = cls.env['stock.location'].create({
            'name': 'Controller Shelf',
            'usage': 'internal',
            'location_id': cls.stock_loc.id,
            'barcode': 'CTRL_LOC_001',
        })
        cls.picking_type_out.barcode = 'CTRL_OPTYPE_001'

    def setUp(self):
        super().setUp()
        self.authenticate('admin', 'admin')

    def _rpc(self, route, **params):
        return self.make_jsonrpc_request(route, params)

    def _create_picking(self, **vals):
        return self.env['stock.picking'].create({
            'picking_type_id': self.picking_type_out.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.cust_loc.id,
            **vals,
        })

    def test_main_barcode(self):
        """Dashboard scan resolves products, locations, operation types and unknown codes"""
        company_id = self.env.company.id
        res = self._rpc('/barcode/main-barcode', code='CTRL_PROD_001', company_id=company_id)
        self.assertEqual(res['type'], 'product')
        self.assertEqual(res['id'], self.product.id)

        # Without an active internal operation type the location scan is rejected
        self.picking_type_internal.active = False
        res = self._rpc('/barcode/main-barcode', code='CTRL_LOC_001', company_id=company_id)
        self.assertEqual(res['type'], 'no_data')

        self.picking_type_internal.active = True
        res = self._rpc('/barcode/main-barcode', code='CTRL_LOC_001', company_id=company_id)
        self.assertEqual(res['type'], 'location')
        picking = self.env['stock.picking'].browse(res['stock_transfer_id'])
        self.assertEqual(picking.location_id, self.location)
        self.assertTrue(picking.with_barcode)

        res = self._rpc('/barcode/main-barcode', code='CTRL_OPTYPE_001', company_id=company_id)
        self.assertEqual(res['type'], 'operation_type')
        picking = self.env['stock.picking'].browse(res['stock_transfer_id'])
        self.assertEqual(picking.picking_type_id, self.picking_type_out)

        res = self._rpc('/barcode/main-barcode', code='UNKNOWN_CODE', company_id=company_id)
        self.assertEqual(res['type'], 'no_data')

    def test_barcode_scanned(self):
        """Scanning a product barcode inside a transfer finds the product"""
        picking = self._create_picking(with_barcode=True)
        res = self._rpc('/barcode/barcode-scanned', barcode='CTRL_PROD_001', picking_id=picking.id)
        self.assertFalse(res['is_error'])
        self.assertEqual(res['res_model'], 'product.product')

    def test_product_location_barcode(self):
        """Transfer view scan creates a move, then increments it on rescan"""
        picking = self._create_picking()
        params = {
            'location_id': self.stock_loc.id,
            'destination': self.cust_loc.id,
            'pick_id': picking.id,
        }
        res = self._rpc('/barcode-location/product-barcode', code='CTRL_LOC_001', **params)
        self.assertEqual(res['type'], 'location')
        self.assertEqual(res['id'], self.location.id)

        res = self._rpc('/barcode-location/product-barcode', code='CTRL_PROD_001', **params)
        self.assertEqual(res['type'], 'product')
        move = self.env['stock.move'].browse(res['id'])
        self.assertEqual(move.product_id, self.product)

        res = self._rpc('/barcode-location/product-barcode', code='CTRL_PROD_001', **params)
        self.assertEqual(res['type'], 'exist_product')
        self.assertEqual(res['quantity'], 2)

        res = self._rpc('/barcode-location/product-barcode', code='UNKNOWN_CODE', **params)
        self.assertFalse(res['type'])

        records = self._rpc('/barcode-location/get-product-data', pick_id=picking.id)
        self.assertTrue(records)
        self.assertEqual(records[0]['product'], self.product.id)

    def test_adjustment_flow(self):
        """Inventory adjustment scan creates a counted quant, lists it and clears it"""
        res = self._rpc('/barcode-adjustment/product-barcode', code='CTRL_LOC_001', location=False)
        self.assertEqual(res['type'], 'location')

        res = self._rpc('/barcode-adjustment/product-barcode',
                        code='CTRL_PROD_001', location=self.location.id)
        self.assertEqual(res['type'], 'product')
        quant = self.env['stock.quant'].browse(res['id'])
        self.assertEqual(quant.inventory_quantity, 1)

        res = self._rpc('/barcode-adjustment/product-barcode',
                        code='CTRL_PROD_001', location=self.location.id)
        self.assertEqual(res['type'], 'exist_product')
        self.assertEqual(res['quantity'], 2)

        data = self._rpc('/barcode-adjustment/get_adjustment_stock_data')
        self.assertIn(quant.id, [line['id'] for line in data])

        self.assertTrue(self._rpc('/barcode-adjustment/cancel_stock_quant', quant_ids=[quant.id]))
        self.assertFalse(quant.inventory_quantity_set)

    def test_batch_routes(self):
        """Batch view helpers: groups check and location scan"""
        res = self._rpc('/barcode-batch/location-package')
        self.assertIn('package', res)
        self.assertIn('location', res)

        picking = self._create_picking()
        batch = self.env['stock.picking.batch'].create({
            'name': 'Controller Batch',
            'picking_ids': [(6, 0, picking.ids)],
        })
        res = self._rpc('/barcode/batch-barcode', code='CTRL_LOC_001', id=batch.id,
                        picking_type='outgoing', locations=False)
        self.assertEqual(res['type'], 'location')
        self.assertEqual(res['location_id'], self.location.id)
        self.assertEqual(res['pick_id'], picking.id)

        res = self._rpc('/barcode/batch-barcode', code='UNKNOWN_CODE', id=batch.id,
                        picking_type='outgoing', locations=False)
        self.assertFalse(res)

    def test_inventory_commands(self):
        """Inventory command route returns report actions for known commands"""
        picking = self._create_picking()
        res = self._rpc('/inventory_commands', code='action_picking', id=picking.id)
        # The document layout wizard is returned first when no report layout is configured
        self.assertIn(res['type'], ('ir.actions.report', 'ir.actions.act_window'))
        self.assertTrue(self._rpc('/inventory_commands', code='unknown', id=picking.id))
