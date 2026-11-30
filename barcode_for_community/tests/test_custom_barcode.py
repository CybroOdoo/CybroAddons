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
from unittest.mock import patch, MagicMock
from odoo.tests.common import TransactionCase
from odoo.addons.barcode_for_community.controllers.custom_barcode import CustomBarcode


class TestCustomBarcode(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestCustomBarcode, cls).setUpClass()
        cls.controller = CustomBarcode()
        cls.product = cls.env['product.product'].create({
            'name': 'Controller Test Product',
            'barcode': 'CTRL_TEST_BC_001',
            'is_storable': True,
        })
        cls.location_src = cls.env.ref('stock.stock_location_stock')
        cls.location_dest = cls.env.ref('stock.stock_location_customers')
        cls.picking_type = cls.env.ref('stock.picking_type_out')
        cls.picking = cls.env['stock.picking'].create({
            'picking_type_id': cls.picking_type.id,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
            'with_barcode': True,
        })
        cls.move = cls.env['stock.move'].create({
            'name': 'Controller Test Move',
            'product_id': cls.product.id,
            'product_uom_qty': 5,
            'product_uom': cls.product.uom_id.id,
            'location_id': cls.location_src.id,
            'location_dest_id': cls.location_dest.id,
            'picking_id': cls.picking.id,
            'with_barcode': True,
        })

    def setUp(self):
        super(TestCustomBarcode, self).setUp()
        self.mock_request = MagicMock()
        self.mock_request.env = self.env
        patcher = patch(
            'odoo.addons.barcode_for_community.controllers.custom_barcode.request',
            new=self.mock_request
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_barcode_model(self):
        """Test the barcode_model controller property"""
        model = self.controller.barcode_model
        self.assertEqual(model._name, 'barcode.management')

    def test_barcode_scanned_operation(self):
        """Test handling barcode scanning operation via controller"""
        res = self.controller.barcode_scanned_operation(self.product.barcode, self.picking.id)
        self.assertIsInstance(res, dict)
        self.assertFalse(res.get('is_error'), "Valid barcode should not return an error")
        self.assertEqual(res.get('res_model'), 'product.product')
        self.assertEqual(res['data'][0]['id'], self.product.id)

    def test_product_barcode(self):
        """Test resolving barcode code to product/location/picking_type data"""
        # Test existing product
        data = self.controller.product_barcode(self.product.barcode, self.env.company.id)
        self.assertEqual(data.get('type'), 'product')
        self.assertEqual(data.get('id'), self.product.id)
        self.assertEqual(data.get('name'), self.product.name)

        # Test non-existing barcode
        data_none = self.controller.product_barcode('NON_EXISTING_12345', self.env.company.id)
        self.assertEqual(data_none.get('type'), 'no_data')

    def test_product_stock_move_barcode(self):
        """Test retrieving product data for a picking's moves/move_lines"""
        data = self.controller.product_stock_move_barcode(self.picking.id)
        self.assertIsInstance(data, list)

    def test_inventory_commands(self):
        """Test inventory report commands through controller"""
        report_action = self.controller.print_pdf_for_inventory_commands('action_slip', self.picking.id)
        self.assertIsInstance(report_action, dict)
        self.assertIn(report_action.get('type'), ['ir.actions.report', 'ir.actions.act_window'])
        res_other = self.controller.print_pdf_for_inventory_commands('other', self.picking.id)
        self.assertTrue(res_other)
