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
"""Tests for delivery CoA handling, delivery checks and storage grouping."""
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaDistributionCommon


@tagged('post_install', '-at_install')
class TestStockPickingDelivery(PharmaDistributionCommon):
    """Delivery orders: batch CoAs, expiry/shelf-life checks, customer checks, storage keys."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_lot = cls.env['product.product'].create({
            'name': 'Delivery Lot Tablet',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'use_expiration_date': True,
            'min_shelf_life_days': 30,
        })

    def test_01_coa_generated_from_qc_specification(self):
        """A missing CoA is generated once from the product QC specification and then reused."""
        self.env['pharma.qc.spec'].create({
            'name': 'Delivery Tablet FG Spec',
            'product_id': self.product_lot.product_tmpl_id.id,
            'stage': 'finished',
            'version': '1.0',
            'parameter_ids': [
                (0, 0, {'parameter_name': 'Assay', 'min_value': 95.0, 'max_value': 105.0}),
                (0, 0, {'parameter_name': 'Water', 'min_value': 0.0, 'max_value': 2.0}),
            ],
        })
        lot = self._create_lot(self.product_lot, 'DLV-COA-001')
        picking = self._create_outgoing_picking(self.product_lot, lot)
        self.assertFalse(picking._get_or_create_lot_coa(False))
        coa = picking._get_or_create_lot_coa(lot)
        self.assertEqual(coa.lot_id, lot)
        self.assertTrue(coa.is_locked)
        actual = dict(zip(coa.coa_line_ids.mapped('parameter'), coa.coa_line_ids.mapped('actual_value')))
        self.assertEqual(actual, {'Assay': 100.0, 'Water': 2.0})
        self.assertEqual(picking._get_or_create_lot_coa(lot), coa)

    def test_02_batch_coa_actions(self):
        """CoA view/download actions need lots and return the batch CoAs."""
        empty = self._create_outgoing_picking(self.product_lot)
        with self.assertRaises(UserError):
            empty.action_view_batch_coas()
        with self.assertRaises(UserError):
            empty.action_download_delivery_coas()

        lot = self._create_lot(self.product_lot, 'DLV-COA-002')
        picking = self._create_outgoing_picking(self.product_lot, lot)
        picking._compute_coa_records()
        self.assertEqual(picking.coa_count, 1)
        action = picking.action_view_batch_coas()
        coa = self.env['pharma.coa'].search(action['domain'])
        self.assertEqual(coa.lot_id, lot)
        self.assertEqual(action['context']['default_picking_id'], picking.id)
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        download = picking.action_download_delivery_coas()
        self.assertEqual(download['type'], 'ir.actions.report')
        self.assertEqual(coa.action_download_coa_pdf()['type'], 'ir.actions.report')

    def test_03_coa_attached_once_per_batch(self):
        """Each delivered batch gets its CoA PDF attached to the delivery only once."""
        lot = self._create_lot(self.product_lot, 'DLV-ATT-001')
        picking = self._create_outgoing_picking(self.product_lot, lot)
        picking._attach_batch_coas()
        picking._attach_batch_coas()
        attachments = self.env['ir.attachment'].search([
            ('res_model', '=', 'stock.picking'), ('res_id', '=', picking.id),
            ('name', '=', 'CoA - DLV-ATT-001.pdf'),
        ])
        self.assertEqual(len(attachments), 1)

    def test_04_validation_blocks_expired_and_short_shelf_life(self):
        """Delivery validation refuses expired lots and lots below the minimum shelf life."""
        # Outgoing to a transit location: validated by hand, not through a shipment.
        transit = self.env['stock.location'].create({'name': 'Test Transit', 'usage': 'transit'})
        expired = self._create_lot(self.product_lot, 'DLV-EXP-001', days_to_expiry=-2)
        picking = self._create_outgoing_picking(self.product_lot, expired, dest=transit)
        with self.assertRaisesRegex(ValidationError, 'is expired'):
            picking.button_validate()

        short = self._create_lot(self.product_lot, 'DLV-SHORT-001', days_to_expiry=10)
        picking = self._create_outgoing_picking(self.product_lot, short, dest=transit)
        with self.assertRaisesRegex(ValidationError, 'minimum shelf-life'):
            picking.button_validate()

    def test_05_delivery_rechecks_customer(self):
        """Outgoing deliveries recheck the customer qualification; other cases are skipped."""
        stranger = self.env['res.partner'].create({'name': 'Delivery Stranger'})
        self._create_outgoing_picking(self.product_otc, partner=stranger)._pharma_check_customer_eligibility()
        receipt = self.env['stock.picking'].create({
            'partner_id': stranger.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.stock_location.id,
        })
        receipt._pharma_check_customer_eligibility()

        cust = self._create_approved_pharmacy(name='Delivery Pharmacy')
        picking = self._create_outgoing_picking(self.product_otc, partner=cust.partner_id)
        picking._pharma_check_customer_eligibility()
        cust.action_block()
        with self.assertRaisesRegex(ValidationError, 'Delivery validation is BLOCKED'):
            picking._pharma_check_customer_eligibility()

    def test_06_storage_condition_keys(self):
        """Moves are grouped by package, storage class or ambient condition."""
        plain_class = self.env['stock.storage.category'].create({'name': 'Plain Class'})
        cold_class = self.env.ref('pharma_distribution.storage_category_cold')
        product_plain = self.env['product.product'].create({
            'name': 'Plain Class Product', 'type': 'consu', 'is_storable': True,
            'storage_category_id': plain_class.id,
        })
        product_cold = self.env['product.product'].create({
            'name': 'Cold Class Product', 'type': 'consu', 'is_storable': True,
            'storage_category_id': cold_class.id,
        })
        move_plain = self._create_outgoing_picking(product_plain).move_ids
        self.assertEqual(move_plain._get_storage_condition_key(), f'class:{plain_class.id}')
        self.assertEqual(move_plain._get_storage_condition_display(), 'Plain Class')
        move_cold = self._create_outgoing_picking(product_cold).move_ids
        # Without the optional pharma_cold_chain module a storage class has no
        # temperature condition, so its moves are grouped by the class itself.
        cold_key = f'class:{cold_class.id}'
        if 'storage_condition_display' in cold_class._fields:
            cold_key = cold_class.storage_condition_display
        self.assertEqual(move_cold._get_storage_condition_key(), cold_key)
        move_ambient = self._create_outgoing_picking(self.product_otc).move_ids
        self.assertEqual(move_ambient._get_storage_condition_key(), 'ambient')
        self.assertEqual(move_ambient._get_storage_condition_display(), 'Ambient')

        package = self.env['stock.package'].create({
            'name': 'PKG-AMB', 'is_storage': True, 'min_temperature': 15.0, 'max_temperature': 25.0,
        })
        lot = self._create_lot(self.product_lot, 'DLV-PKG-001')
        pkg_picking = self._create_outgoing_picking(self.product_lot, lot)
        pkg_picking.move_line_ids.result_package_id = package
        self.assertEqual(pkg_picking.move_ids._get_storage_condition_key(), 'ambient')

        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.stock_location.id,
            'move_ids': [(0, 0, {
                'product_id': self.product_otc.id,
                'product_uom_qty': 1.0,
                'location_id': self.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': self.stock_location.id,
            })],
        })
        self.assertFalse(receipt.move_ids._get_storage_condition_key())
        self.assertFalse(receipt.move_ids._get_storage_condition_display())

    def test_07_reservation_skips_expired_and_short_lots(self):
        """Outgoing reservation only takes lots that are valid long enough."""
        expired = self._create_lot(self.product_lot, 'RES-EXP-001', days_to_expiry=-2, lot_status='released')
        short = self._create_lot(self.product_lot, 'RES-SHORT-001', days_to_expiry=10, lot_status='released')
        good = self._create_lot(self.product_lot, 'RES-GOOD-001', days_to_expiry=400, lot_status='released')
        Quant = self.env['stock.quant']
        for lot in (expired, short, good):
            Quant._update_available_quantity(self.product_lot, self.stock_location, 5.0, lot_id=lot)
        gathered = Quant.with_context(pharma_exclude_expired_lots=True)._gather(
            self.product_lot, self.stock_location)
        self.assertNotIn(expired, gathered.lot_id)
        self.assertNotIn(short, gathered.lot_id)
        self.assertIn(good, gathered.lot_id)

        picking = self._create_outgoing_picking(self.product_lot, qty=5.0)
        picking.action_assign()
        self.assertEqual(picking.move_line_ids.lot_id, good)
