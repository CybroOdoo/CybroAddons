# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
import unittest

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.pharma_dispatch.models.dispatch_tools import internal_write

from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestWorkflowReview(PharmaDispatchCommon):
    """Dispatch findings of the workflow review of 4 December 2026."""

    def _fill_pod(self, shipment):
        shipment.write({'received_by': 'Store Pharmacist',
                        'receiver_signature': self.SIGNATURE})

    # #2 -------------------------------------------------------------------
    def test_context_key_does_not_skip_dispatch_rule(self):
        shipment = self._created_shipment()
        picking = shipment.delivery_ids.picking_id
        picking.move_ids.picked = True
        with self.assertRaisesRegex(UserError, 'not dispatched yet'):
            picking.with_context(pharma_shipment_validation=True).button_validate()
        self.assertNotEqual(picking.state, 'done')

    # S1 -------------------------------------------------------------------
    def test_checklist_cancelled_when_shipment_goes_back_to_draft(self):
        shipment = self._ready_to_dispatch(self._cold_shipment())
        passed = shipment.checklist_id
        self.assertEqual(passed.state, 'passed')
        shipment.action_reset_draft()
        self.assertEqual(passed.state, 'cancelled')
        self.assertEqual(shipment.checklist_state, 'cancelled')
        shipment.action_ready()
        self.assertNotEqual(shipment.checklist_id, passed)
        self.assertEqual(shipment.checklist_state, 'in_progress')
        with self.assertRaisesRegex(UserError, 'has not passed'):
            shipment.action_dispatch()
        self._pass_checklist(shipment)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_checklist_of_other_classes_does_not_count(self):
        shipment = self._ready_to_dispatch(self._cold_shipment())
        old = shipment.checklist_id
        # As if a delivery of another class had joined since the check.
        old.sudo().temperature_summary = 'Ambient 15–25 °C'
        with self.assertRaisesRegex(UserError, 'Start a new checklist'):
            shipment.action_dispatch()
        shipment.action_start_checklist()
        self.assertEqual(old.state, 'cancelled')
        self.assertEqual(shipment.checklist_id.temperature_summary, shipment.temperature_summary)
        self._pass_checklist(shipment)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    # S3 -------------------------------------------------------------------
    def test_dispatch_with_lines_not_marked_picked(self):
        picking = self._delivery([(self.cold, 10), (self.cool, 10)])
        shipment = self._created_shipment(picking)
        # Only one of the packed lines was ticked as picked.
        picking.move_line_ids[:1].picked = True
        self._dispatched(shipment)
        self.assertEqual(picking.state, 'done')
        self.assertEqual(sum(picking.move_ids.mapped('quantity')), 20)
        self.assertFalse(picking.backorder_ids)
        self.assertEqual(len(shipment.line_ids), 2)

    # S5 -------------------------------------------------------------------
    def test_damaged_quantity_comes_back_on_a_draft_return(self):
        cold = self._delivery([(self.cold, 150)])  # VAC-A 100 + VAC-B 50
        ambient = self._delivery([(self.ambient, 10)])
        shipment = self._dispatched(self._created_shipment(cold | ambient))
        self.assertEqual(cold.state, 'done')
        cold_delivery = shipment.delivery_ids.filtered(lambda d: d.picking_id == cold)
        by_lot = {line.lot_id: line for line in cold_delivery.line_ids}
        self.assertEqual(set(by_lot), {self.lot_a, self.lot_b})
        by_lot[self.lot_a].write({'damaged_qty': 3})
        by_lot[self.lot_b].write({'damaged_qty': 2})
        self.assertEqual(cold_delivery.damaged_qty, 5)
        self._fill_pod(shipment)
        shipment.arrived_intact = 'no'
        cold_delivery.write({'arrival_damaged': True, 'arrival_reason': 'Cold box crushed'})
        shipment.action_mark_delivered()
        returned = cold_delivery.return_picking_id
        self.assertTrue(returned)
        self.assertEqual(shipment.return_picking_ids, returned)
        self.assertEqual(returned.state, 'draft')
        self.assertEqual(returned.return_id, cold)
        self.assertEqual(returned.partner_id, cold.partner_id)
        self.assertEqual(returned.location_id, self.customers)
        self.assertEqual(returned.move_ids.product_id, self.cold)
        self.assertEqual(sum(returned.move_ids.mapped('product_uom_qty')), 5)
        self.assertEqual(returned.move_ids.origin_returned_move_id, cold.move_ids)
        self.assertEqual(
            {(ml.lot_id, ml.quantity) for ml in returned.move_line_ids},
            {(self.lot_a, 3), (self.lot_b, 2)})
        self.assertTrue(all(m.state == 'draft' for m in returned.move_ids))
        # The intact ambient delivery gets no return.
        ambient_delivery = shipment.delivery_ids - cold_delivery
        self.assertFalse(ambient_delivery.return_picking_id)
        action = shipment.action_view_returns()
        self.assertEqual(action['res_id'], returned.id)

    def test_damage_return_with_returns_module(self):
        """With Returns & Recall: the draft return goes to the returns
        quarantine as "Damaged in Transit" and, once validated, opens the
        sales-return deviation for the batch."""
        if 'pharma_return_type' not in self.env['stock.picking']._fields:
            raise unittest.SkipTest('needs pharma_returns_recall')
        quarantine = self.env['stock.location'].sudo().create({
            'name': 'Returns Quarantine', 'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id})
        self.env.company.sudo().pharma_returns_quarantine_location_id = quarantine
        shipment = self._dispatched(self._cold_shipment(qty=10))
        line = shipment.line_ids
        line.write({'damaged_qty': 4})
        self._fill_pod(shipment)
        shipment.arrived_intact = 'no'
        shipment.delivery_ids.write({'arrival_damaged': True, 'arrival_reason': 'Box crushed'})
        shipment.action_mark_delivered()
        returned = shipment.return_picking_ids
        self.assertEqual(returned.state, 'draft')
        self.assertEqual(returned.location_dest_id, quarantine)
        self.assertEqual(returned.pharma_return_type, 'damaged')
        self.assertEqual(returned.pharma_return_reason, 'Box crushed')
        returned = returned.sudo()
        returned.action_confirm()
        self.assertEqual({(ml.lot_id, ml.quantity) for ml in returned.move_line_ids},
                         {(line.lot_id, 4)})
        returned.move_ids.picked = True
        returned.button_validate()
        self.assertEqual(returned.state, 'done')
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            self.cold, quarantine, line.lot_id), 4)
        self.assertEqual(returned.pharma_deviation_id.stage, 'sales_return')
        self.assertEqual(returned.pharma_deviation_id.lot_id, line.lot_id)

    # #5 ------------------------------------------------------------------
    def test_customer_checked_again_at_ready_and_dispatch(self):
        """A customer blocked, or not approved, after the sale order stops the
        shipment at Mark Ready and at Dispatch."""
        record = self.env['customer'].sudo().create({
            'name': self.customer.name, 'email': 'pharmacy@example.com',
            'partner_id': self.customer.id})
        self.customer.sudo().pharma_customer_id = record
        shipment = self._created_shipment()
        shipment.write(self._dispatch_vals(shipment))
        self.assertIn('has not been approved', shipment.ready_issues)
        with self.assertRaisesRegex(UserError, 'has not been approved'):
            shipment.action_ready()
        record.sudo().write({'state': 'approved'})
        shipment.invalidate_recordset(['ready_issues'])
        self.assertFalse(shipment.ready_issues)
        shipment.action_ready()
        # Blocked after loading: the vehicle does not leave.
        record.sudo().is_blocked = True
        with self.assertRaisesRegex(ValidationError, 'BLOCKED'):
            shipment.action_dispatch()
        self.assertEqual(shipment.state, 'ready')

    def test_damaged_quantity_entered_on_the_delivery_row(self):
        """Shipped and received are read-only on the delivery row; the damaged
        quantity is typed there, booked on the batches earliest expiry first,
        and the received quantity follows."""
        from datetime import date
        cold = self._delivery([(self.cold, 150)])  # VAC-A 100 + VAC-B 50
        shipment = self._dispatched(self._created_shipment(cold))
        delivery = shipment.delivery_ids
        self.assertEqual((delivery.shipped_qty, delivery.damaged_qty, delivery.received_qty),
                         (150, 0, 150))
        self._fill_pod(shipment)
        shipment.arrived_intact = 'no'
        with self.assertRaises(ValidationError):
            delivery.write({'arrival_damaged': True, 'damaged_qty': 151})
        delivery.write({'arrival_damaged': True, 'arrival_reason': 'Crushed',
                        'damaged_qty': 110})
        self.assertEqual(delivery.received_qty, 40)
        first, second = delivery.line_ids.sorted(
            lambda line: (line.expiration_date or date.max, line.id))
        self.assertEqual(first.damaged_qty, min(110, first.quantity))
        self.assertEqual(second.damaged_qty, 110 - first.damaged_qty)
        self.assertEqual(sum(delivery.line_ids.mapped('received_qty')), 40)
        # Unticked: the delivery arrived intact after all, the damage is cleared.
        delivery.arrival_damaged = False
        self.assertEqual(delivery.damaged_qty, 0)
        delivery.write({'arrival_damaged': True, 'damaged_qty': 5})
        shipment.action_mark_delivered()
        self.assertEqual(sum(delivery.return_picking_id.move_line_ids.mapped('quantity')), 5)
        with self.assertRaisesRegex(UserError, 'on the road'):
            delivery.damaged_qty = 6

    def test_damaged_quantity_needs_the_delivery_ticked(self):
        shipment = self._dispatched()
        line = shipment.line_ids[:1]
        line.write({'damaged_qty': 1})
        self._fill_pod(shipment)
        shipment.arrived_intact = 'no'
        with self.assertRaisesRegex(UserError, 'tick the deliveries'):
            shipment.action_mark_delivered()
        line.delivery_id.write({'arrival_damaged': True, 'arrival_reason': 'Wet'})
        shipment.action_mark_delivered()
        self.assertEqual(line.delivery_id.return_picking_id.move_ids.product_uom_qty, 1)

    def test_no_damage_no_return(self):
        shipment = self._dispatched()
        self._fill_pod(shipment)
        shipment.action_mark_delivered()
        self.assertFalse(shipment.return_count)

    # S6 -------------------------------------------------------------------
    def test_active_contract_terms_are_checked_again(self):
        transporter = self.env['res.partner'].sudo().create(
            {'name': 'Road Movers', 'is_company': True, 'transport_role': 'transporter'})
        contract = self.env['pharma.transport.contract'].with_user(self.qa_user).create({
            'transporter_id': transporter.id, 'date_start': '2026-01-01',
            'date_end': '2030-12-31', 'service_ambient': True})
        contract.document_ids = self.env['ir.attachment'].with_user(self.qa_user).create(
            {'name': 'contract.pdf', 'raw': b'%PDF-1.4'})
        contract.action_activate()
        with self.assertRaisesRegex(UserError, 'at least one service'), self.env.cr.savepoint():
            contract.service_ambient = False
        contract.service_ambient = True
        with self.assertRaisesRegex(UserError, 'Attach the signed contract'), self.env.cr.savepoint():
            contract.document_ids = [Command.clear()]
        with self.assertRaisesRegex(UserError, 'already ended'), self.env.cr.savepoint():
            contract.date_end = '2026-06-30'
        overlapping = self.env['pharma.transport.contract'].sudo().create({
            'transporter_id': transporter.id, 'date_start': '2031-01-01',
            'date_end': '2035-12-31', 'service_ambient': True,
            'document_ids': [Command.set(contract.document_ids.ids)]})
        overlapping.action_activate()
        with self.assertRaisesRegex(UserError, 'already has an active contract'), self.env.cr.savepoint():
            overlapping.with_user(self.qa_user).date_start = '2029-01-01'
        contract.service_cold_chain = True  # still meets every rule
        self.assertTrue(contract.service_cold_chain)

    # S7 -------------------------------------------------------------------
    def test_proof_of_delivery_frozen_once_delivered(self):
        shipment = self._dispatched()
        self._fill_pod(shipment)
        shipment.action_mark_delivered()
        for vals in ({'received_by': 'Someone else'}, {'arrived_intact': 'no'},
                     {'receipt_note': 'Edited later'}):
            with self.assertRaisesRegex(UserError, 'proof of delivery .* is closed'):
                shipment.write(vals)

    def test_logger_busy_in_another_company(self):
        other_company = self.env['res.company'].sudo().create({'name': 'Other Pharma'})
        shipment = self._dispatched(self._cold_shipment())
        self.assertTrue(shipment.logger_ids)
        with internal_write():
            shipment.sudo().company_id = other_company
        second = self._loaded(self._cold_shipment(product=self.cool),
                              loggers=False, vehicle_number='KL-07-ZZ-9999',
                              driver_ids=[Command.set(self.driver_3.ids)])
        second.delivery_ids.logger_ids = shipment.logger_ids
        self._pass_checklist(second)
        # The dispatcher works in the main company only: the other company's
        # shipment is invisible to them, the logger is still on its vehicle.
        second = second.with_context(allowed_company_ids=self.env.company.ids)
        self.assertFalse(second.search_count([('id', '=', shipment.id)]))
        with self.assertRaisesRegex(UserError, 'still travelling with shipment'):
            second.action_dispatch()
