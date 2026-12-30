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
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.pharma_dispatch.models.dispatch_tools import shipment_validation

from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestShipment(PharmaDispatchCommon):
    """Dispatch from a validated delivery: checklist, documents, temperature
    log and QA excursion decision, proof of delivery and the QA release gate."""

    FRONT = 'Cargo-space temperature (calibrated probe)'

    # ------------------------------------------------------------------
    # Shipment from the delivery order
    # ------------------------------------------------------------------
    def test_dispatch_creates_shipment_from_delivery(self):
        picking = self._validated_delivery()
        shipment = self._created_shipment(picking)
        self.assertTrue(shipment.name.startswith('SHP/'))
        self.assertEqual(shipment.state, 'draft')
        self.assertEqual(shipment.delivery_ids.picking_id, picking)
        self.assertEqual(shipment.partner_id, self.customer)
        self.assertEqual(shipment.delivery_ids.storage_class_id, self.ambient_class)
        self.assertFalse(shipment.temperature_controlled)
        self.assertEqual(shipment.checklist_template_id, self.template)
        self.assertEqual(len(shipment.line_ids), 1)
        line = shipment.line_ids
        self.assertEqual(line.product_id, self.ambient)
        self.assertEqual(line.lot_id, self.lot_c)
        self.assertEqual(line.quantity, 40)
        self.assertTrue(line.package_id)
        self.assertEqual(shipment.package_ids, line.package_id)
        self.assertEqual(shipment.package_count, 1)
        self.assertEqual(picking.shipment_count, 1)
        self.assertEqual(picking.dispatch_status, 'fully_assigned')
        self.assertEqual(picking.pharma_shipment_id, shipment)
        with self.assertRaisesRegex(UserError, 'already on shipment'):
            picking.action_create_shipment()

    def test_deliveries_validated_only_by_dispatch(self):
        """A customer delivery is validated by its shipment's Dispatch: by
        hand it is refused, with or without a shipment."""
        picking = self._delivery([(self.ambient, 40)])
        picking.move_ids.picked = True
        with self.assertRaisesRegex(UserError, 'put it on a shipment'):
            picking.button_validate()
        shipment = self._created_shipment(picking)
        with self.assertRaisesRegex(UserError, 'not dispatched yet'):
            picking.button_validate()
        self._ready_to_dispatch(shipment)
        with self.assertRaisesRegex(UserError, 'not dispatched yet'):
            picking.button_validate()
        self.assertEqual(picking.state, 'assigned')
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.quantity, 40)
        self.assertTrue(any('validated at dispatch' in body and picking.name in body
                            for body in shipment.message_ids.mapped('body')))

    def test_dispatch_refused_keeps_deliveries_open(self):
        """When a delivery cannot be validated, the shipment does not leave."""
        picking = self._delivery([(self.ambient, 40)])
        shipment = self._ready_to_dispatch(self._created_shipment(picking))
        self.lot_c.sudo().lot_status = 'recalled'
        with self.assertRaises(UserError):
            shipment.action_dispatch()
        self.assertEqual(shipment.state, 'ready')
        self.assertEqual(picking.state, 'assigned')

    def test_ready_starts_the_checklist(self):
        """Marking a cold-chain shipment ready starts its checklist; the
        result is posted on the shipment, which can then be dispatched."""
        shipment = self._loaded(self._cold_shipment())
        checklist = shipment.checklist_id
        self.assertTrue(checklist)
        self.assertEqual(checklist.state, 'in_progress')
        self.assertEqual(checklist.shipment_id, shipment)
        self.assertEqual(checklist.partner_id, self.customer)
        self.assertEqual(checklist.picking_ids, shipment.picking_ids)
        self.assertEqual(checklist.action_open_shipment()['res_id'], shipment.id)
        self._answer(checklist)
        checklist.action_complete()
        self.assertEqual(checklist.state, 'passed')
        self.assertIn(checklist.name, shipment.message_ids[0].body)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')
        self.assertEqual(set(shipment.picking_ids.mapped('state')), {'done'})

    def test_cold_chain_delivered_without_shipment_readings(self):
        """Temperatures come from cold storage monitoring: a cold-chain
        shipment closes with its proof of delivery even with no reading."""
        shipment = self._dispatched(self._cold_shipment())
        # Readings are locked once dispatched: drop the pre-loading ones in SQL.
        self.env.cr.execute('DELETE FROM pharma_shipment_temperature WHERE shipment_id = %s',
                            [shipment.id])
        self.env.invalidate_all()
        self.assertFalse(shipment.temperature_ids)
        shipment.write({'received_by': 'Pharmacist A', 'receiver_signature': self.SIGNATURE})
        shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')

    def test_checklist_needs_template_and_vehicle(self):
        picking = self._delivery([(self.cold, 10)], template=False)
        shipment = self._created_shipment(picking)
        self.assertTrue(shipment.temperature_controlled)
        # No template on the delivery: the company's first one is taken.
        self.assertEqual(shipment.checklist_template_id,
                         self.env['pharma.dispatch.checklist.template'].search(
                             [('high_security', '=', False)], limit=1))
        shipment.checklist_template_id = False
        with self.assertRaisesRegex(UserError, 'vehicle number'):
            shipment.action_start_checklist()
        shipment.vehicle_number = self.VEHICLE
        with self.assertRaisesRegex(UserError, 'checklist template'):
            shipment.action_start_checklist()
        # The template of the delivery order is copied to its next shipment.
        shipment.action_cancel()
        self.assertFalse(picking.pharma_shipment_id)
        picking.checklist_template_id = self.template
        shipment = self._created_shipment(picking)
        self.assertEqual(shipment.checklist_template_id, picking.checklist_template_id)
        shipment.vehicle_number = self.VEHICLE
        self._start(shipment)
        with self.assertRaisesRegex(UserError, 'already has a checklist'):
            shipment.action_start_checklist()

    def test_checklist_reading_asked_per_cold_class(self):
        """A reading checked against the shipment range is asked once per
        cold-chain class, with that class's range."""
        self.box_type.sudo().qualified_class_ids += self.frozen_class
        frozen = self.env['product.product'].sudo().create({
            'name': 'Test Plasma', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': self.frozen_class.id})
        self._released_stock(frozen, 'PLS-A', 10)
        cold_picking = self._delivery([(self.cold, 5)])
        frozen_picking = self._delivery([(frozen, 5)])
        shipment = self._created_shipment(cold_picking | frozen_picking)
        self.assertEqual(len(shipment.delivery_ids), 2)
        self.assertEqual(shipment.temperature_summary, 'Frozen -25–-15 °C, Cold 2–8 °C')
        checklist = self._start(self._loaded(shipment))
        fronts = checklist.line_ids.filtered(lambda line: line.name.startswith(self.FRONT))
        self.assertEqual(len(fronts), 2)
        self.assertEqual(sorted(fronts.mapped('max_value')), [-15.0, 8.0])
        self.assertEqual(fronts.storage_class_id, self.cold_class | self.frozen_class)
        self.assertTrue(checklist.temperature_controlled)
        self._answer(checklist)
        checklist.action_complete()
        # The pre-loading readings go to the delivery of their class.
        frozen_delivery = shipment.delivery_ids.filtered(lambda d: d.storage_class_id == self.frozen_class)
        self.assertEqual(len(frozen_delivery.temperature_ids), 1)
        self.assertFalse(shipment.temperature_ids.filtered('is_excursion'))

    def test_ambient_shipment_needs_no_checklist(self):
        shipment = self._loaded(self._created_shipment())
        with self.assertRaisesRegex(UserError, 'no cold-chain delivery'):
            shipment.action_start_checklist()
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_cannot_dispatch_with_unfinished_checklist(self):
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        with self.assertRaisesRegex(UserError, 'has not passed'):
            shipment.action_dispatch()  # in progress
        self._answer(checklist)
        with self.assertRaisesRegex(UserError, 'has not passed'):
            shipment.action_dispatch()  # answered but not completed
        checklist.action_complete()
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_dispatch_requires_transport_details(self):
        shipment = self._created_shipment()
        with self.assertRaisesRegex(UserError, 'ready'):
            shipment.action_dispatch()  # a draft never leaves
        with self.assertRaisesRegex(UserError, 'transporter'):
            shipment.action_ready()  # no transporter, not ready
        self.assertEqual(shipment.state, 'draft')
        shipment.transporter_id = self.carrier
        with self.assertRaisesRegex(UserError, 'Assign at least one driver'):
            shipment.action_ready()  # no driver, not ready
        self.assertIn('Assign at least one driver', shipment.ready_issues)
        shipment.driver_ids = self.driver | self.driver_2
        shipment.action_ready()
        with self.assertRaisesRegex(UserError, 'transporter cannot be removed'):
            shipment.transporter_id = False
        with self.assertRaisesRegex(UserError, 'needs at least one driver'):
            shipment.driver_ids = False
        shipment.driver_ids = self.driver | self.driver_2  # drivers unchanged
        with self.assertRaisesRegex(UserError, 'vehicle number'):
            shipment.action_dispatch()
        shipment.vehicle_number = self.VEHICLE
        with self.assertRaisesRegex(UserError, 'expected delivery date'):
            shipment.action_dispatch()
        shipment.expected_delivery_date = fields.Datetime.now() + timedelta(days=1)
        with self.assertRaisesRegex(UserError, 'transport document type'):
            shipment.action_dispatch()
        shipment.write({'transport_doc_type': 'lr', 'transport_doc_number': 'LR-1',
                        'transport_doc_date': fields.Date.today(),
                        'vehicle_seal_no': 'S-1'})
        shipment.action_dispatch()  # ambient: no checklist
        self.assertEqual(shipment.state, 'dispatched')
        self.assertEqual(len(shipment.driver_ids), 2)
        with self.assertRaises(UserError):
            shipment.action_mark_delivered()  # no proof of delivery yet
        shipment.write({'received_by': 'Pharmacist A'})
        with self.assertRaisesRegex(UserError, 'signature'):
            shipment.action_mark_delivered()
        shipment.receiver_signature = self.SIGNATURE
        shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')
        self.assertTrue(shipment.delivered_date)
        self.assertFalse(shipment.has_discrepancy)

    def test_expected_date_not_before_dispatch(self):
        shipment = self._created_shipment()
        with self.assertRaises(ValidationError):
            shipment.sudo().write({'dispatch_date': '2030-01-02 00:00:00',
                            'expected_delivery_date': '2030-01-01 00:00:00'})

    def test_received_on_within_dispatch_and_expected_delivery(self):
        """Received On falls between the dispatch and the expected delivery,
        both included, even when that is later than now."""
        draft = self._created_shipment()
        with self.assertRaisesRegex(ValidationError, 'not been dispatched'):
            draft.write({'received_date': fields.Datetime.now()})
        shipment = self._dispatched()
        left = shipment.dispatch_date
        shipment.expected_delivery_date = left + timedelta(hours=1)
        with self.assertRaisesRegex(ValidationError, 'must be between'):
            shipment.write({'received_date': left - timedelta(minutes=1)})
        with self.assertRaisesRegex(ValidationError, 'must be between'):
            shipment.write({'received_date': left + timedelta(minutes=61)})
        shipment.write({'received_date': left + timedelta(minutes=30)})
        # Moving the expected delivery before a recorded receipt is refused too.
        with self.assertRaisesRegex(ValidationError, 'must be between'):
            shipment.write({'expected_delivery_date': left + timedelta(minutes=10)})
        # Both ends are inside the window.
        shipment.write({'received_date': shipment.expected_delivery_date})
        shipment.write({'received_date': left, 'received_by': 'Pharmacist',
                        'receiver_signature': self.SIGNATURE})
        shipment.action_mark_delivered()
        self.assertEqual(shipment.delivered_date, left)

    def test_transport_documents_dated_by_the_dispatch(self):
        """Transport document and e-way bill are dated by the time the vehicle
        leaves; the e-way bill must still run then."""
        shipment = self._created_shipment()
        tomorrow = fields.Date.context_today(shipment) + timedelta(days=1)
        with self.assertRaisesRegex(ValidationError, 'transport document'):
            shipment.write({'transport_doc_date': tomorrow})
        shipment.write({'transport_doc_date': False})
        with self.assertRaisesRegex(ValidationError, 'e-way bill'):
            shipment.write({'eway_bill_date': tomorrow})
        shipment.write({'eway_bill_date': False})
        with self.assertRaisesRegex(ValidationError, 'before the bill date'):
            shipment.write({'eway_bill_date': fields.Date.context_today(shipment),
                            'eway_bill_valid_until': fields.Datetime.now() - timedelta(days=3)})
        shipment.write({'eway_bill_date': False, 'eway_bill_valid_until': False})
        shipment.write({'eway_bill_number': 'EWB-1',
                        'eway_bill_date': fields.Date.context_today(shipment),
                        'eway_bill_valid_until': fields.Datetime.now() + timedelta(minutes=1)})
        with self.assertRaisesRegex(ValidationError, 'expired'):
            shipment.sudo().write({'dispatch_date': fields.Datetime.now() + timedelta(hours=2)})

    def test_undone_delivery_cannot_dispatch(self):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id,
            'location_dest_id': self.customers.id,
        })
        with self.assertRaisesRegex(UserError, 'not packed'):
            picking.action_create_shipment()

    def test_cancelled_shipment_allows_new_one(self):
        picking = self._validated_delivery()
        first = self._created_shipment(picking)
        first.action_cancel()
        self.assertEqual(first.delivery_ids.picking_id, picking, 'kept as history')
        self.assertFalse(picking.pharma_shipment_id)
        self.assertEqual(picking.dispatch_status, 'not_assigned')
        second = self._created_shipment(picking)
        self.assertNotEqual(first, second)
        self.assertEqual(second.line_ids.quantity, 40)
        with self.assertRaisesRegex(UserError, 'on another shipment'):
            first.action_reset_draft()
        self.assertEqual(len(picking.shipment_ids), 2)
        self.assertEqual(picking.shipment_count, 1, 'cancelled shipments are not counted')

    # ------------------------------------------------------------------
    # Pre-loading checklist
    # ------------------------------------------------------------------
    def test_cold_checklist_skips_ambient_checks(self):
        checklist = self._start(self._loaded(self._cold_shipment()))
        names = checklist.line_ids.mapped('name')
        self.assertNotIn('Cargo-space temperature (ambient vehicle)', names)
        self.assertTrue([n for n in names if 'Reefer' in n])
        with self.assertRaisesRegex(UserError, 'Answer every check'):
            checklist.action_complete()  # unanswered

    def test_checklist_photo_required(self):
        checklist = self._start(self._loaded(self._cold_shipment()))
        self._answer(checklist)
        checklist.line_ids.filtered('photo_required')[:1].photo = False
        with self.assertRaisesRegex(UserError, 'photo'):
            checklist.action_complete()

    def test_critical_failure_rejects_vehicle(self):
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        self._answer(checklist, failing=('No pests',))
        checklist.action_complete()
        self.assertEqual(checklist.state, 'rejected')
        with self.assertRaises(UserError):
            checklist.with_user(self.qa_user).action_override()
        with self.assertRaises(UserError):
            shipment.action_dispatch()
        # another vehicle is checked
        shipment.vehicle_number = 'KL-07-CD-5678'
        self._pass_checklist(shipment)
        self.assertEqual(shipment.checklist_count, 2)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_major_failure_needs_qa_override(self):
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        self._answer(checklist, failing=('GPS tracker',))
        checklist.action_complete()
        self.assertEqual(checklist.state, 'failed')
        with self.assertRaises(UserError):
            shipment.action_dispatch()
        checklist.override_reason = 'GPS replaced by phone tracking for this trip'
        with self.assertRaises(AccessError):
            checklist.action_override()  # the operator is not QA
        qa_checklist = checklist.with_user(self.qa_user)
        qa_checklist.override_reason = False
        with self.assertRaises(UserError):
            qa_checklist.action_override()  # no reason
        qa_checklist.override_reason = 'GPS replaced by phone tracking for this trip'
        qa_checklist.action_override()
        self.assertEqual(checklist.state, 'passed')
        self.assertTrue(checklist.overridden)
        self.assertEqual(checklist.overridden_by, self.qa_user)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_minor_failure_does_not_block(self):
        checklist = self._start(self._loaded(self._cold_shipment()))
        self._answer(checklist, failing=('Fire extinguisher',))
        checklist.action_complete()
        self.assertEqual(checklist.state, 'passed')
        self.assertEqual(checklist.failed_minor_count, 1)

    def test_cold_chain_reading_out_of_range_rejects(self):
        shipment = self._cold_shipment()
        checklist = self._start(self._loaded(shipment))
        self.assertEqual(checklist.line_ids.filtered(
            lambda line: line.name.startswith(self.FRONT)).max_value, 8.0)
        self._answer(checklist, readings={self.FRONT: 9.1})
        checklist.action_complete()
        self.assertEqual(checklist.state, 'rejected')
        self.assertFalse(shipment.temperature_ids)

    def test_cold_chain_pass_logs_preloading_temperatures(self):
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        self._answer(checklist)
        checklist.action_complete()
        self.assertEqual(checklist.state, 'passed')
        self.assertEqual(len(shipment.temperature_ids), 1)
        self.assertFalse(shipment.excursion_count)
        self.assertEqual(shipment.state, 'ready')

    def test_zero_reading_counts_as_answer(self):
        around_zero = self.env['stock.storage.category'].sudo().create({
            'name': 'Test Chilled',
            'pharma_temp_min': -5.0, 'pharma_temp_max': 5.0})
        self.box_type.sudo().qualified_class_ids += around_zero
        product = self.env['product.product'].sudo().create({
            'name': 'Test Chilled Serum', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': around_zero.id})
        self._released_stock(product, 'SER-A', 10)
        checklist = self._start(self._loaded(self._cold_shipment(product)))
        line = checklist.line_ids.filtered(lambda entry: entry.check_type == 'numeric')[:1]
        self.assertEqual(line.result, 'pending')
        line.value_numeric = 0.0
        self.assertEqual(line.result, 'pass')

    def test_dispatch_blocked_when_vehicle_changed(self):
        shipment = self._loaded(self._cold_shipment())
        self._pass_checklist(shipment)
        shipment.vehicle_number = 'KL-07-ZZ-0001'
        with self.assertRaisesRegex(UserError, 'was done on vehicle'):
            shipment.action_dispatch()
        shipment.vehicle_number = self.VEHICLE
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    # ------------------------------------------------------------------
    # Temperature log and QA excursion decision
    # ------------------------------------------------------------------
    def test_temperature_excursion_rejected_then_delivered(self):
        shipment = self._dispatched(self._cold_shipment())
        shipment.write({'received_by': 'Pharmacist A',
                        'receiver_signature': self.SIGNATURE})
        self.assertEqual(len(shipment.temperature_ids), 1)  # pre-loading reading
        self._record(shipment, 5.0)
        self.assertFalse(shipment.excursion_decision)
        self.assertEqual(shipment.state, 'dispatched')
        self._record(shipment, 11.5)
        self.assertEqual(shipment.excursion_count, 1)
        self.assertEqual(shipment.excursion_decision, 'pending')
        self.assertEqual(shipment.recorded_max, 11.5)
        self.assertEqual(shipment.state, 'on_hold')
        qa_shipment = shipment.with_user(self.qa_user)
        with self.assertRaisesRegex(UserError, 'review remarks'):
            qa_shipment.action_reject_excursion()
        qa_shipment.excursion_review_note = 'Exposure beyond the stability data.'
        qa_shipment.action_reject_excursion()
        self.assertEqual(shipment.excursion_decision, 'rejected')
        self.assertEqual(shipment.excursion_reviewed_by, self.qa_user)
        self.assertEqual(shipment.state, 'on_hold')
        with self.assertRaises(UserError):
            qa_shipment.action_accept_excursion()  # nothing pending any more
        # The goods reach the customer: the rejected products go back with
        # the proof of delivery, so the held shipment can be delivered.
        shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')

    def test_temperature_excursion_pending_blocks_delivery(self):
        shipment = self._dispatched(self._cold_shipment())
        shipment.write({'received_by': 'Pharmacist A',
                        'receiver_signature': self.SIGNATURE})
        self._record(shipment, 11.5)
        self.assertEqual(shipment.state, 'on_hold')
        with self.assertRaisesRegex(UserError, 'QA must decide'):
            shipment.action_mark_delivered()

    def test_temperature_excursion_accepted_resumes_transit(self):
        shipment = self._dispatched(self._cold_shipment())
        shipment.action_in_transit()
        self._record(shipment, 0.5)
        self.assertEqual(shipment.state, 'on_hold')
        with self.assertRaises(UserError):
            shipment.action_mark_delivered()
        shipment.with_user(self.qa_user).action_accept_excursion()
        self.assertEqual(shipment.excursion_decision, 'accepted')
        self.assertEqual(shipment.state, 'in_transit')
        # A later excursion needs a new decision.
        self._record(shipment, 12.0)
        self.assertEqual(shipment.excursion_count, 2)
        self.assertEqual(shipment.excursion_decision, 'pending')
        self.assertEqual(shipment.state, 'on_hold')
        shipment.with_user(self.qa_user).action_accept_excursion()
        self.assertEqual(shipment.state, 'in_transit')
        shipment.write({'received_by': 'Pharmacist A',
                        'receiver_signature': self.SIGNATURE})
        shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')
        with self.assertRaisesRegex(UserError, 'closed'):
            self._record(shipment, 5.0)

    def test_only_qa_decides_excursion(self):
        shipment = self._dispatched(self._cold_shipment())
        self._record(shipment, 15.0)
        self.assertEqual(shipment.state, 'on_hold')
        with self.assertRaises(AccessError):
            shipment.action_accept_excursion()
        with self.assertRaises(AccessError):
            shipment.excursion_review_note = 'Operator opinion'
        shipment.with_user(self.qa_user).excursion_review_note = 'QA remark'
        with self.assertRaises(AccessError):
            shipment.action_reject_excursion()
        self.assertEqual(shipment.excursion_decision, 'pending')
        self.assertEqual(shipment.state, 'on_hold')

    def test_temperature_log_kept_after_dispatch(self):
        shipment = self._dispatched(self._cold_shipment())
        shipment.write({'received_by': 'Pharmacist A',
                        'receiver_signature': self.SIGNATURE})
        self.assertTrue(shipment.temperature_ids)
        # Only an administrator may delete readings at all; even they cannot
        # once the vehicle has left.
        admin = self.env.ref('base.user_admin')
        with self.assertRaisesRegex(UserError, 'cannot be deleted'):
            shipment.temperature_ids[:1].with_user(admin).unlink()

    def test_pod_shortage_and_damage(self):
        draft = self._created_shipment(self._validated_delivery(qty=10))
        with self.assertRaisesRegex(UserError, 'on the road'):
            draft.line_ids.damaged_qty = 5
        shipment = self._dispatched(draft)
        line = shipment.line_ids
        self.assertEqual(line.received_qty, 10)
        # Only the damage is entered: the received quantity follows from it.
        with self.assertRaisesRegex(UserError, 'enter the damaged quantity'):
            line.received_qty = 5
        with self.assertRaises(ValidationError):
            line.write({'damaged_qty': 11})
        line.write({'damaged_qty': 2})
        self.assertEqual(line.received_qty, 8)
        self.assertEqual(line.shortage_qty, 0)
        shipment.write({'received_by': 'Pharmacist A', 'arrived_intact': 'yes',
                        'receiver_signature': self.SIGNATURE})
        # Damaged goods did not arrive intact: the delivery is ticked, with a reason.
        with self.assertRaisesRegex(UserError, 'has a damaged quantity'):
            shipment.action_mark_delivered()
        shipment.arrived_intact = 'no'
        shipment.delivery_ids.write({'arrival_damaged': True, 'arrival_reason': 'Crushed'})
        shipment.action_mark_delivered()
        self.assertTrue(shipment.has_discrepancy)
        self.assertEqual(shipment.return_count, 1)
        with self.assertRaisesRegex(UserError, 'on the road'):
            line.damaged_qty = 3

    def test_arrived_intact_no_marks_only_the_ticked_delivery(self):
        """A damaged cold box does not make the ambient delivery look damaged."""
        ambient = self._delivery([(self.ambient, 10)])
        cold = self._delivery([(self.cold, 5)])
        shipment = self._created_shipment(ambient | cold)
        self.assertEqual(len(shipment.delivery_ids), 2)
        cold_line = shipment.delivery_ids.filtered(lambda d: d.picking_id == cold)
        with self.assertRaisesRegex(UserError, 'on the road'):
            cold_line.arrival_damaged = True
        self._dispatched(shipment)
        shipment.write({'received_by': 'Pharmacist A', 'arrived_intact': 'no',
                        'receiver_signature': self.SIGNATURE})
        with self.assertRaisesRegex(UserError, 'tick the deliveries'):
            shipment.action_mark_delivered()
        cold_line.arrival_damaged = True
        with self.assertRaisesRegex(UserError, 'Give the reason'):
            shipment.action_mark_delivered()
        cold_line.arrival_reason = 'Cold box lid cracked'
        with self.assertRaisesRegex(UserError, 'Enter the damaged quantity'):
            shipment.action_mark_delivered()
        cold_line.line_ids.write({'damaged_qty': 1})
        shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')
        self.assertTrue(shipment.has_discrepancy)
        by_picking = {d.picking_id: d.arrived_intact for d in shipment.delivery_ids}
        self.assertEqual(by_picking, {ambient: True, cold: False})
        self.assertIn('Cold box lid cracked', cold.message_ids[:1].body)
        self.assertNotIn('did not arrive intact', ambient.message_ids[:1].body or '')
        with self.assertRaisesRegex(UserError, 'on the road'):
            cold_line.arrival_reason = 'changed later'

    def test_arrived_intact_yes_covers_every_delivery(self):
        shipment = self._dispatched(self._created_shipment(
            self._delivery([(self.ambient, 10)]) | self._delivery([(self.cold, 5)])))
        shipment.arrived_intact = 'no'
        shipment.delivery_ids.write({'arrival_damaged': True, 'arrival_reason': 'Wet'})
        shipment.write({'arrived_intact': 'yes', 'received_by': 'Pharmacist A',
                        'receiver_signature': self.SIGNATURE})
        self.assertFalse(shipment.delivery_ids.filtered('arrival_damaged'))
        shipment.action_mark_delivered()
        self.assertTrue(all(shipment.delivery_ids.mapped('arrived_intact')))
        self.assertFalse(shipment.has_discrepancy)

    # ------------------------------------------------------------------
    # QA release gate
    # ------------------------------------------------------------------
    def test_reservation_takes_released_lot_only(self):
        """A customer delivery skips the older quarantined batch and reserves
        only the released one."""
        product = self.env['product.product'].sudo().create({
            'name': 'Test Syrup', 'is_storable': True, 'tracking': 'lot'})
        quarantined = self._released_stock(
            product, 'SYR-Q', 100, status='quarantine', in_date='2020-01-01 00:00:00')
        released = self._released_stock(product, 'SYR-R', 20)
        picking = self._delivery([(product, 10)])
        self.assertEqual(picking.move_line_ids.lot_id, released)
        self.assertEqual(picking.move_line_ids.quantity, 10)
        partial = self._delivery([(product, 50)], check_assigned=False)
        self.assertEqual(partial.move_line_ids.lot_id, released)
        self.assertEqual(sum(partial.move_line_ids.mapped('quantity')), 10,
                         'only the released stock left is reserved')
        self.assertNotIn(quarantined, (picking | partial).move_line_ids.lot_id)

    def test_unreleased_batch_cannot_be_delivered(self):
        self.lot_c.sudo().lot_status = 'approved'  # QC approved, not QA released
        picking = self._delivery([(self.ambient, 40)], check_assigned=False)
        self.assertFalse(picking.move_line_ids, 'an unreleased batch is not reserved')
        # Picked by hand all the same: validation refuses it.
        picking.move_ids.move_line_ids = [Command.create({
            'product_id': self.ambient.id, 'lot_id': self.lot_c.id, 'quantity': 40,
            'location_id': self.stock.id, 'location_dest_id': self.customers.id,
            'picking_id': picking.id,
        })]
        picking.move_ids.picked = True
        with self.assertRaisesRegex(UserError, 'QA-released'):
            with shipment_validation():
                picking.button_validate()

    def test_batch_recalled_after_delivery_blocks_shipment(self):
        """A delivery whose batch is not released still joins its customer's
        draft shipment, but the shipment cannot be marked ready."""
        picking = self._validated_delivery()
        self.lot_c.sudo().lot_status = 'recalled'
        shipment = self._created_shipment(picking)
        self.assertIn('Batches not QA-released: TAB-A', shipment.ready_issues)
        self._loaded(shipment, ready_error='not QA-released')
        with self.assertRaisesRegex(UserError, 'not QA-released'):
            shipment.action_dispatch()

    def test_batch_put_on_hold_blocks_dispatch(self):
        shipment = self._ready_to_dispatch(self._created_shipment())
        self.lot_c.sudo().lot_status = 'on_hold'
        with self.assertRaisesRegex(UserError, 'not QA-released'):
            shipment.action_dispatch()
        self.lot_c.sudo().lot_status = 'released'
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def test_challan_number_given_on_dispatch(self):
        shipment = self._ready_to_dispatch(self._created_shipment())
        self.assertFalse(shipment.challan_number)
        shipment.action_dispatch()
        self.assertRegex(shipment.challan_number, r'^DC/\d{2}-\d{2}/\d{5}$')

    def test_line_value_and_dates(self):
        self.lot_c.sudo().write({'manufacture_date': '2026-01-01', 'expiry_date': '2028-12-31'})
        line = self._created_shipment().line_ids
        self.assertEqual(line.price_unit, 12.5)
        self.assertEqual(line.value, 500.0)
        self.assertEqual(str(line.expiration_date), '2028-12-31')
        self.assertEqual(str(line.manufacture_date), '2026-01-01')

    def test_reports_render(self):
        shipment = self._loaded(self._created_shipment(), vehicle_seal_no='S-123')
        Report = self.env['ir.actions.report']
        html = Report._render_qweb_html(
            'pharma_dispatch.report_packing_list', shipment.ids)[0].decode()
        self.assertIn('Packing List', html)
        self.assertIn('TAB-A', html)
        self.assertIn('S-123', html)
        html = Report._render_qweb_html(
            'pharma_dispatch.report_delivery_challan', shipment.ids)[0].decode()
        self.assertIn('DRAFT', html)
        self.assertIn('not valid for transport', html)
        # A single copy, without the Original / Duplicate / Triplicate labels.
        self.assertEqual(html.count('DELIVERY CHALLAN'), 1)
        for label in ('Original for Consignee', 'Duplicate for Transporter',
                      'Triplicate for Consignor'):
            self.assertNotIn(label, html)
        shipment.action_dispatch()
        html = Report._render_qweb_html(
            'pharma_dispatch.report_delivery_challan', shipment.ids)[0].decode()
        self.assertIn(shipment.challan_number, html)
        self.assertNotIn('not valid for transport', html)

    def test_challan_number_per_financial_year(self):
        shipment = self._created_shipment()
        shipment.sudo().write({'dispatch_date': '2027-02-10 09:00:00',
                               'expected_delivery_date': '2027-02-11 09:00:00'})
        self.assertRegex(shipment._next_challan_number(), r'^DC/26-27/\d{5}$')
        shipment.sudo().write({'dispatch_date': '2027-04-02 09:00:00',
                               'expected_delivery_date': '2027-04-03 09:00:00'})
        first = shipment._next_challan_number()
        self.assertEqual(first, 'DC/27-28/00001')
        self.assertLessEqual(len(first), 16)

    def test_challan_taxes(self):
        company = self.env.company
        country = company.account_fiscal_country_id or self.env.ref('base.in')
        tax = self.env['account.tax'].sudo().create({
            'name': 'GST 12%', 'amount': 12.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'country_id': country.id,
            'tax_group_id': self.env['account.tax.group'].sudo().create(
                {'name': 'GST', 'country_id': country.id}).id})
        self.ambient.sudo().taxes_id = tax
        shipment = self._created_shipment()
        line = shipment.line_ids
        self.assertEqual(line.tax_ids, tax)
        self.assertEqual(line.value, 500.0)
        self.assertAlmostEqual(line.tax_amount, 60.0)
        self.assertAlmostEqual(shipment.amount_total, 560.0)
        self.assertTrue(shipment._challan_shows_tax())
        summary = shipment._challan_tax_summary()
        self.assertEqual(len(summary), 1)
        self.assertAlmostEqual(summary[0]['amount'], 60.0)
        # The reason is free text and does not change the tax.
        shipment.transport_reason = 'Stock Transfer to Own Branch'
        self.assertTrue(shipment._challan_shows_tax())
        self.assertAlmostEqual(shipment.amount_total, 560.0)

    def test_eway_bill_expected_above_limit(self):
        shipment = self._created_shipment()
        if shipment.currency_id.name != 'INR':
            self.skipTest('company currency is not INR')
        self.assertFalse(shipment.eway_bill_expected)
        shipment.line_ids.sudo().price_unit = 2000.0
        self.assertTrue(shipment.eway_bill_expected)

    def test_gst_state_code(self):
        partner = self.env['res.partner'].sudo().create(
            {'name': 'Kerala Pharma', 'vat': '32AAACH5678K1Z2'})
        self.assertEqual(partner._pharma_gst_state_code(), '32')

    def test_challan_shows_licences_and_transport_docs(self):
        self.customer.sudo().write({'pharma_dl_20b': 'KL-EKM-123/20B',
                                    'pharma_dl_21b': 'KL-EKM-123/21B'})
        shipment = self._created_shipment()
        shipment.write({'transport_doc_type': 'lr', 'transport_doc_number': 'LR-7781',
                        'eway_bill_number': '3310 2233 4455', 'transport_reason': 'Supply to Customer'})
        html = self.env['ir.actions.report']._render_qweb_html(
            'pharma_dispatch.report_delivery_challan', shipment.ids)[0].decode()
        for text in ('KL-EKM-123/20B', 'KL-EKM-123/21B', 'LR-7781', '3310 2233 4455',
                     'Supply to Customer', 'Lorry Receipt'):
            self.assertIn(text, html)

    # ------------------------------------------------------------------
    # One shipment at a time per driver
    # ------------------------------------------------------------------
    def test_driver_takes_one_shipment_at_a_time(self):
        """A driver or escort on a dispatched, in-transit or on-hold shipment
        cannot be put on another one, and is free again once it is delivered."""
        first = self._dispatched(driver_ids=[Command.set((self.driver | self.driver_2).ids)])
        second = self._shipment_from()
        self.assertNotEqual(first, second)
        second.transporter_id = self.carrier
        with self.assertRaisesRegex(ValidationError, 'Driver One is already travelling with shipment'):
            second.driver_ids = self.driver
        with self.assertRaisesRegex(ValidationError, 'Escort Two is already travelling'):
            second.driver_ids = self.driver_2 | self.driver_3
        # Another driver of the same transporter is fine.
        second.driver_ids = self.driver_3
        for state in ('in_transit', 'on_hold'):
            first.sudo().state = state
            with self.assertRaisesRegex(ValidationError, 'already travelling'):
                second.driver_ids = self.driver | self.driver_3
        first.sudo().state = 'delivered'
        second.driver_ids = self.driver | self.driver_2 | self.driver_3
        self.assertEqual(second.driver_ids, self.driver | self.driver_2 | self.driver_3)

    def test_driver_on_two_drafts_only_one_leaves(self):
        """Two draft shipments may share a driver, but only one dispatches:
        the other lists the driver as a ready issue and cannot leave."""
        first = self._ready_to_dispatch(self._shipment_from())
        second = self._ready_to_dispatch(self._shipment_from())
        self.assertNotEqual(first, second)
        first.action_dispatch()
        second.invalidate_recordset(['ready_issues'])
        self.assertIn('already travelling with shipment %s' % first.name,
                      second.ready_issues)
        with self.assertRaisesRegex(UserError, 'already travelling with shipment'):
            second.action_dispatch()
        self.assertEqual(second.state, 'ready')
        # Swapping in a free driver lets it leave.
        second.driver_ids = self.driver_3
        second.action_dispatch()
        self.assertEqual(second.state, 'dispatched')
