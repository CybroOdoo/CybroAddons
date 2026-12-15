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
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AqmCommon


@tagged('post_install', '-at_install', 'aqm')
class TestPickingFlow(AqmCommon):
    """Receipt -> checks -> validate / failure wizard -> stock & CoQ."""

    def _qty_in(self, product, location):
        return sum(self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', '=', location.id)]).mapped('quantity'))

    def _open_failure_wizard(self, picking):
        action = picking.button_validate()
        self.assertIsInstance(action, dict)
        self.assertEqual(action['res_model'], 'quality.check.failure.wizard')
        return self.env['quality.check.failure.wizard'].browse(action['res_id'])

    # ------------------------------------------------------- check creation
    def test_confirm_creates_checks_for_matching_category_only(self):
        picking = self._create_receipt([(self.product, 10), (self.product_2, 5),
                                        (self.product_uninspected, 3)])
        checks = picking.check_ids
        self.assertEqual(set(checks.mapped('product_id').ids), {self.product.id, self.product_2.id})
        self.assertEqual(picking.qc_count, 2)
        check = checks.filtered(lambda c: c.product_id == self.product)
        self.assertEqual(check.point_id, self.point_receipt)
        self.assertEqual(check.team_id, self.team)
        self.assertEqual(check.user_id, self.qc_user)
        self.assertEqual(check.qty_to_check, 10)

    def test_point_without_category_applies_to_all_products(self):
        self.point_receipt.product_categ_ids = [Command.clear()]
        picking = self._create_receipt([(self.product_uninspected, 3)])
        self.assertEqual(len(picking.check_ids), 1)

    def test_archived_point_creates_nothing(self):
        self.point_receipt.active = False
        picking = self._create_receipt([(self.product, 3)])
        self.assertFalse(picking.check_ids)

    def test_assign_does_not_duplicate_checks(self):
        picking = self._create_receipt([(self.product, 10)])
        picking.action_assign()
        picking.action_assign()
        self.assertEqual(len(picking.check_ids), 1)

    def test_point_on_other_operation_type_is_ignored(self):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.delivery_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1,
                                         'location_id': self.stock_location.id,
                                         'location_dest_id': self.customer_location.id})],
        })
        picking.action_confirm()
        self.assertFalse(picking.check_ids)

    # ----------------------------------------------------------- validation
    def test_validate_blocked_while_checks_pending(self):
        picking = self._create_receipt([(self.product, 10)])
        with self.assertRaises(UserError):
            picking.button_validate()

    def test_validate_after_all_checks_passed(self):
        picking = self._create_receipt([(self.product, 10), (self.product_2, 4)])
        for check in picking.check_ids:
            self._run(check, 'pass')
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._qty_in(self.product, self.stock_location), 10)
        appraisal = self.env['quality.cost.appraisal'].search([('check_id', 'in', picking.check_ids.ids)])
        self.assertEqual(len(appraisal), 2)
        self.assertEqual(set(appraisal.mapped('vendor_id').ids), {self.vendor.id})

    def test_failed_check_emails_vendor(self):
        picking = self._create_receipt([(self.product, 10)])
        check = picking.check_ids
        check.action_start()
        check.action_fail()
        mails = self._mails_to(self.vendor.email)
        self.assertEqual(len(mails), 1)
        self.assertIn(picking.name, mails.body_html)
        # receipt failures are costed when the wizard is processed, not on fail
        self.assertFalse(self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)]))

    def test_failed_check_opens_wizard_with_quantities(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail', qty_passed=6, qty_failed=4)
        wizard = self._open_failure_wizard(picking)
        self.assertEqual(wizard.picking_id, picking)
        self.assertEqual(wizard.line_ids.total_qty, 4)
        self.assertEqual(wizard.line_ids.return_qty, 4)
        self.assertNotEqual(picking.state, 'done')

    def test_store_to_stock_all_failed_goes_to_damaged(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail')
        wizard = self._open_failure_wizard(picking)
        wizard.action_store_to_stock()
        self.assertEqual(picking.state, 'done')
        damaged = wizard._get_or_create_damaged_location()
        self.assertEqual(damaged.usage, 'internal')
        self.assertEqual(self._qty_in(self.product, damaged), 10)
        self.assertEqual(self._qty_in(self.product, self.stock_location), 0)
        failure = self.env['quality.cost.internal.failure'].search([('check_id', '=', picking.check_ids.id)])
        self.assertEqual(len(failure), 1)
        self.assertEqual(failure.failed_qty, 10)
        self.assertEqual(failure.vendor_id, self.vendor)

    def test_store_to_stock_partial_split(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail', qty_passed=7, qty_failed=3)
        wizard = self._open_failure_wizard(picking)
        wizard.action_store_to_stock()
        damaged = wizard._get_or_create_damaged_location()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._qty_in(self.product, self.stock_location), 7)
        self.assertEqual(self._qty_in(self.product, damaged), 3)

    def test_configured_failed_location_is_used(self):
        loc = self.env['stock.location'].create({
            'name': 'Quarantine', 'usage': 'internal', 'location_id': self.warehouse.view_location_id.id})
        self.env['ir.config_parameter'].sudo().set_str(
            'advanced_quality_management.qc_failed_location_id', str(loc.id))
        picking = self._create_receipt([(self.product, 2)])
        self._run(picking.check_ids, 'fail')
        self._open_failure_wizard(picking).action_store_to_stock()
        self.assertEqual(self._qty_in(self.product, loc), 2)

    def test_return_all_failed_products(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail')
        wizard = self._open_failure_wizard(picking)
        wizard.action_return_products()
        # nothing received -> original receipt cancelled
        self.assertEqual(picking.state, 'cancel')

    def test_return_partial_keeps_passed_quantity(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail', qty_passed=6, qty_failed=4)
        wizard = self._open_failure_wizard(picking)
        wizard.line_ids.return_qty = 4
        wizard.action_return_products()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._qty_in(self.product, self.stock_location), 6)
        return_picking = self.env['stock.picking'].search([('return_id', '=', picking.id)])
        self.assertEqual(len(return_picking), 1)
        self.assertEqual(return_picking.location_dest_id, self.supplier_location)
        self.assertEqual(sum(return_picking.move_ids.mapped('product_uom_qty')), 4)

    def test_return_qty_validation(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail')
        wizard = self._open_failure_wizard(picking)
        wizard.line_ids.return_qty = 11
        with self.assertRaises(UserError):
            wizard.action_return_products()
        wizard.line_ids.return_qty = -1
        with self.assertRaises(UserError):
            wizard.action_return_products()

    def test_vendor_return_validation_records_internal_failure(self):
        self.env['ir.config_parameter'].sudo().set_str(
            'advanced_quality_management.minimum_return_charge', '2.5')
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail')
        wizard = self._open_failure_wizard(picking)
        wizard.action_return_products()
        return_picking = self.env['stock.picking'].search([('return_id', '=', picking.id)])
        # the stock has not been received (receipt cancelled) so force the qty
        return_picking.move_ids.quantity = 10
        return_picking.button_validate()
        self.assertEqual(return_picking.state, 'done')
        failure = self.env['quality.cost.internal.failure'].search([
            ('picking_id', '=', return_picking.id), ('failure_type', '=', 'return_to_vendor')])
        self.assertEqual(len(failure), 1)
        self.assertEqual(failure.material_loss, 10 * 2.5)

    # -------------------------------------------------------- scan wizard
    def test_scan_wizard_opens_check_for_product_barcode(self):
        picking = self._create_receipt([(self.product, 10)])
        wiz = self.env['quality.scan.qr.wizard'].create({
            'scanned_code': ' AQM-BOLT-001 ', 'mode': 'picking', 'picking_id': picking.id})
        action = wiz.action_process_scan()
        self.assertEqual(action['res_id'], picking.check_ids.id)

    def test_scan_wizard_unknown_code(self):
        wiz = self.env['quality.scan.qr.wizard'].create({'scanned_code': 'NOPE', 'mode': 'general'})
        with self.assertRaises(UserError):
            wiz.action_process_scan()

    # ------------------------------------------------------- vendor scoring
    def test_vendor_score_and_purchase_warning(self):
        picking = self._create_receipt([(self.product, 10)])
        self._run(picking.check_ids, 'fail')
        self.vendor.invalidate_recordset()
        self.assertEqual(self.vendor.total_inspections, 1)
        self.assertEqual(self.vendor.failed_inspections, 1)
        self.assertEqual(self.vendor.qc_pass_rate, 0.0)

        self.env['ir.config_parameter'].sudo().set_str(
            'advanced_quality_management.quality_fail_limit', '1')
        po = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_qty': 1})],
        })
        self.assertIn('Steel Bolt', po.quality_fail_warning)
        self.env['ir.config_parameter'].sudo().set_str(
            'advanced_quality_management.quality_fail_limit', '0')
        po.invalidate_recordset(['quality_fail_warning'])
        self.assertFalse(po.quality_fail_warning)


@tagged('post_install', '-at_install', 'aqm')
class TestCustomerReturn(AqmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.return_type = cls.receipt_type  # customer returns land on the receipt operation type

    def _customer_return(self, qty=2):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.return_type.id,
            'partner_id': self.customer.id,
            'location_id': self.customer_location.id,
            'location_dest_id': self.stock_location.id,
            'move_ids': [Command.create({
                'product_id': self.product.id, 'product_uom_qty': qty,
                'location_id': self.customer_location.id,
                'location_dest_id': self.stock_location.id})],
        })
        picking.action_confirm()
        return picking

    def test_failed_return_creates_single_external_failure(self):
        picking = self._customer_return()
        check = picking.check_ids
        self._run(check, 'fail')
        ext = self.env['quality.cost.external.failure'].search([('picking_id', '=', picking.id)])
        self.assertEqual(len(ext), 1)
        self.assertEqual(ext.alert_id, check.alert_id)
        # no internal failure for customer returns
        self.assertFalse(self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)]))
        self._open = self.env['quality.check.failure.wizard'].browse(picking.button_validate()['res_id'])
        self._open.action_store_to_stock()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(
            self.env['quality.cost.external.failure'].search_count([('picking_id', '=', picking.id)]), 1,
            "validation must not create a second external failure for the same product")

    def test_external_failure_requires_customer_return(self):
        receipt = self._create_receipt([(self.product, 1)])
        with self.assertRaises(Exception):
            with self.cr.savepoint():
                self.env['quality.cost.external.failure'].create({
                    'complaint_ref': 'X', 'product_id': self.product.id, 'picking_id': receipt.id})
        with self.assertRaises(Exception):
            with self.cr.savepoint():
                self.env['quality.cost.external.failure'].create({
                    'complaint_ref': 'X', 'product_id': self.product.id})
