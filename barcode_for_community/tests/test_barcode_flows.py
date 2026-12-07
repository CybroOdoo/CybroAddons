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

from unittest.mock import patch

from odoo.addons.barcode_for_community.models.barcode_management import BarcodeManagement
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestBarcodeFlows(TransactionCase):
    """End-to-end barcode flows: returns, batches, locations and labels."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.model = cls.env['barcode.management']
        cls.stock_loc = cls.env.ref('stock.stock_location_stock')
        cls.cust_loc = cls.env.ref('stock.stock_location_customers')
        cls.picking_type_out = cls.env.ref('stock.picking_type_out')
        cls.picking_type_internal = cls.env.ref('stock.picking_type_internal')
        cls.picking_type_internal.active = True
        cls.shelf = cls.env['stock.location'].create({
            'name': 'Flow Shelf', 'usage': 'internal', 'location_id': cls.stock_loc.id,
            'barcode': 'FLOW_SHELF'})
        cls.shelf_2 = cls.env['stock.location'].create({
            'name': 'Flow Shelf 2', 'usage': 'internal', 'location_id': cls.stock_loc.id,
            'barcode': 'FLOW_SHELF_2'})
        product_vals = {'type': 'consu', 'is_storable': True}
        cls.desk = cls.env['product.product'].create({**product_vals, 'name': 'Flow Desk', 'barcode': 'FLOW_DESK'})
        cls.cabinet = cls.env['product.product'].create({**product_vals, 'name': 'Flow Cabinet'})
        cls.screen = cls.env['product.product'].create({**product_vals, 'name': 'Flow Screen'})
        quant = cls.env['stock.quant']
        quant._update_available_quantity(cls.desk, cls.stock_loc, 10)
        quant._update_available_quantity(cls.cabinet, cls.stock_loc, 2)

    def _delivery(self, lines):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.picking_type_out.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.cust_loc.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'location_id': self.stock_loc.id,
                'location_dest_id': self.cust_loc.id,
            }) for product, qty in lines],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    def _scan(self, picking, product, times):
        for _i in range(times):
            self.model._handle_barcode_scan(picking, "", product)

    def test_scanned_lines_are_picked(self):
        """Scanned quantities are flagged as picked so validation keeps them"""
        picking = self._delivery([(self.desk, 2)])
        self._scan(picking, self.desk, 1)
        self.assertTrue(picking.move_line_ids.filtered('is_barcode_scanned').picked)
        self.assertTrue(picking.move_ids.picked)

    def test_batch_validation_keeps_scanned_pickings(self):
        """A partly available picking whose scanned lines are complete stays in the batch and is done"""
        self.picking_type_out.create_backorder = 'always'
        picking_desks = self._delivery([(self.desk, 4)])
        picking_mixed = self._delivery([(self.cabinet, 2), (self.screen, 3)])
        batch = self.env['stock.picking.batch'].create({
            'name': 'Flow Batch',
            'picking_ids': [(6, 0, (picking_desks | picking_mixed).ids)],
        })
        batch.action_confirm()

        # The unreserved screens are listed on the batch screen
        unavailable = batch.get_barcode_batch_unavailable_moves()
        self.assertEqual([move['product_name'] for move in unavailable], ['Flow Screen'])

        self._scan(picking_desks, self.desk, 4)
        self._scan(picking_mixed, self.cabinet, 2)
        batch.action_barcode_validate()

        self.assertEqual(picking_desks.state, 'done')
        self.assertEqual(picking_mixed.state, 'done')
        self.assertIn(picking_mixed, batch.picking_ids)
        self.assertEqual(picking_mixed.move_ids.filtered(lambda m: m.product_id == self.cabinet).quantity, 2)
        backorder = self.env['stock.picking'].search([('backorder_id', '=', picking_mixed.id)])
        self.assertEqual(backorder.move_ids.product_id, self.screen)

    def _mixed_batch(self, name):
        picking_desks = self._delivery([(self.desk, 4)])
        picking_mixed = self._delivery([(self.cabinet, 2), (self.screen, 3)])
        batch = self.env['stock.picking.batch'].create({
            'name': name,
            'picking_ids': [(6, 0, (picking_desks | picking_mixed).ids)],
        })
        batch.action_confirm()
        return batch, picking_desks, picking_mixed

    def test_batch_validation_scanned_but_not_picked(self):
        """Lines scanned without the picked flag (older scans, edits) are still processed"""
        self.picking_type_out.create_backorder = 'always'
        batch, picking_desks, picking_mixed = self._mixed_batch('Flow Batch Legacy')
        self._scan(picking_desks, self.desk, 4)
        self._scan(picking_mixed, self.cabinet, 2)
        # Simulate lines scanned before the module flagged them as picked
        scanned = (picking_desks | picking_mixed).move_line_ids
        scanned.picked = False
        self.assertTrue(all(scanned.mapped('is_barcode_scanned')))

        batch.action_barcode_validate()
        self.assertEqual(picking_mixed.state, 'done')
        self.assertIn(picking_mixed, batch.picking_ids)
        backorder = self.env['stock.picking'].search([('backorder_id', '=', picking_mixed.id)])
        self.assertEqual(backorder.move_ids.product_id, self.screen)

    def test_batch_validation_asks_backorder(self):
        """A partly scanned transfer in a batch gets the backorder question"""
        self.picking_type_out.create_backorder = 'ask'
        batch, picking_desks, picking_mixed = self._mixed_batch('Flow Batch Ask')
        self._scan(picking_desks, self.desk, 4)
        self._scan(picking_mixed, self.cabinet, 2)
        action = batch.action_barcode_validate()
        self.assertEqual(action['res_model'], 'stock.backorder.confirmation')
        self.assertIn((4, picking_mixed.id), action['context']['default_pick_ids'])

    def test_batch_validation_warns_on_detached(self):
        """A transfer with nothing scanned is removed from the batch with a warning, not silently"""
        batch, picking_desks, picking_mixed = self._mixed_batch('Flow Batch Warn')
        self._scan(picking_desks, self.desk, 4)
        action = batch.action_barcode_validate()
        self.assertEqual(picking_desks.state, 'done')
        self.assertNotIn(picking_mixed, batch.picking_ids)
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn(picking_mixed.name, action['params']['message'])

    def test_picking_validation_scanned_but_not_picked(self):
        """Single transfer validation also processes scanned lines that are not flagged as picked"""
        self.picking_type_out.create_backorder = 'always'
        picking = self._delivery([(self.cabinet, 2), (self.screen, 3)])
        self._scan(picking, self.cabinet, 2)
        picking.move_line_ids.picked = False
        picking.action_barcode_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.filtered(lambda m: m.product_id == self.cabinet).quantity, 2)

    def test_backorder_question(self):
        """Partial validation asks about the backorder when the operation type says 'Ask'"""
        self.picking_type_out.create_backorder = 'ask'
        picking = self._delivery([(self.desk, 3)])
        self._scan(picking, self.desk, 1)
        action = picking.with_context(skip_sms=True).button_validate()
        self.assertIsInstance(action, dict)
        self.assertEqual(action['res_model'], 'stock.backorder.confirmation')

    def test_barcode_return(self):
        """Return creates a return transfer and opens it in the barcode screen"""
        picking = self._delivery([(self.desk, 1)])
        self._scan(picking, self.desk, 1)
        picking.with_context(skip_sms=True).button_validate()
        self.assertEqual(picking.state, 'done')

        action = picking.action_barcode_return()
        self.assertEqual(action['tag'], 'custom_location_client_action')
        return_picking = self.env['stock.picking'].browse(action['params']['id'])
        self.assertEqual(return_picking.return_id, picking)
        self.assertEqual(return_picking.move_ids.product_id, self.desk)
        # The return's demand is the delivered quantity, not 0
        self.assertEqual(return_picking.move_ids.product_uom_qty, 1)
        self.assertFalse(return_picking.with_barcode)

        # Scanning the returned product and validating needs no zero-demand confirmation
        self.model._handle_barcode_scan(return_picking, "", self.desk)
        result = return_picking.action_barcode_validate()
        self.assertTrue(result is True or result.get('res_model') != 'stock.zero.demand.confirmation')
        self.assertEqual(return_picking.state, 'done')

    def test_barcode_return_requires_done(self):
        """A return cannot be created for a transfer that is not done"""
        picking = self._delivery([(self.desk, 1)])
        with self.assertRaises(Exception):
            picking.action_barcode_return()

    def test_internal_source_location_first(self):
        """On an internal transfer a location scanned first is the source, the next one the destination"""
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.picking_type_internal.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.stock_loc.id,
            'with_barcode': True,
        })
        self.model.add_stock_location(picking.id, picking_type='internal', data=[{'id': self.shelf.id}],
                                      res_model='stock.location')
        self.assertEqual(picking.location_id, self.shelf)
        self.assertTrue(picking.source_location_scanned)

        self._scan(picking, self.desk, 1)
        line = picking.move_line_ids
        self.assertEqual(line.location_id, self.shelf)

        self.model.add_stock_location(picking.id, picking_type='internal', data=[{'id': self.shelf_2.id}],
                                      res_model='stock.location')
        self.assertEqual(line.location_id, self.shelf)
        self.assertEqual(line.location_dest_id, self.shelf_2)

    def test_location_scan_without_storage_locations(self):
        """Scanning a location while Storage Locations is off explains why"""
        with patch.object(BarcodeManagement, 'return_barcode_models',
                          return_value={'product.product': 'barcode', 'stock.picking': 'name'}):
            res = self.model.search_barcode_in_models('FLOW_SHELF', False)
            self.assertTrue(res['is_error'])
            self.assertIn('Storage Locations', res['message'])
            res = self.model.search_barcode_in_models('UNKNOWN_FLOW_CODE', False)
            self.assertEqual(res['message'], 'Nothing has been found for this barcode')

    def _render_labels(self, mode):
        html, _report_type = self.env['ir.actions.report']._render_qweb_html(
            'barcode_for_community.report_barcode_pdf_download', [], data={'mode': mode})
        return html.decode()

    def test_label_reports(self):
        """Labels show the record names and the commands sheet has barcodes"""
        html = self._render_labels('product.product')
        self.assertIn('Flow Desk', html)
        self.assertNotIn('WH/Stock', html)

        html = self._render_labels('stock.location')
        self.assertIn(self.shelf.complete_name, html)

        self.picking_type_out.barcode = 'FLOW_OUT'
        html = self._render_labels('stock.picking.type')
        self.assertIn(self.picking_type_out.name, html)

        html = self._render_labels('inventory_commands')
        self.assertIn('alt="Barcode action_validate"', html)
        self.assertIn('src="data:image/png;base64,', html)
        self.assertIn('VALIDATE', html)
