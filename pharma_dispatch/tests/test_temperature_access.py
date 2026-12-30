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
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestTemperatureAndAccess(PharmaDispatchCommon):
    """Logger readings against the class range and each product's own range,
    cold boxes and loggers per delivery, and the fields users cannot forge."""

    def _mixed_cold_shipment(self):
        """Dispatched: one Cold 2–8 °C delivery holding a 2–8 °C vaccine and a
        2–10 °C insulin in the same cold box, monitored by ``logger``."""
        picking = self._delivery([(self.cold, 10), (self.cool, 10)])
        self.assertEqual(picking.pharma_storage_class_id, self.cold_class)
        self.assertEqual(len(picking.move_line_ids.result_package_id), 1)
        return self._dispatched(self._created_shipment(picking))

    # ------------------------------------------------------------------
    # Alert on the class range, hold on the product range
    # ------------------------------------------------------------------
    def test_only_products_outside_their_own_range_are_held(self):
        shipment = self._mixed_cold_shipment()
        vaccine = shipment.line_ids.filtered(lambda line: line.product_id == self.cold)
        insulin = shipment.line_ids.filtered(lambda line: line.product_id == self.cool)
        reading = self._record(shipment, 9.0, logger=self.logger)
        self.assertEqual(reading.delivery_id, shipment.delivery_ids)
        self.assertTrue(reading.is_excursion, 'outside the class range: alert')
        self.assertTrue(reading.is_hold)
        self.assertEqual(reading.held_products, self.cold.display_name)
        self.assertTrue(vaccine.excursion_hold)
        self.assertFalse(insulin.excursion_hold, 'a 2–10 °C product tolerates 9 °C')
        self.assertEqual(shipment.held_line_ids, vaccine)
        self.assertEqual(shipment.state, 'on_hold')
        self.assertEqual(shipment.excursion_decision, 'pending')
        shipment.with_user(self.qa_user).action_accept_excursion()
        self.assertEqual(shipment.state, 'in_transit')
        # Beyond 10 °C both products are held and QA decides again.
        self._record(shipment, 11.0, logger=self.logger)
        self.assertTrue(insulin.excursion_hold)
        self.assertEqual(shipment.state, 'on_hold')
        self.assertEqual(shipment.excursion_count, 2)

    def test_alert_without_hold_keeps_travelling(self):
        picking = self._delivery([(self.cool, 10)])
        shipment = self._dispatched(self._created_shipment(picking))
        reading = self._record(shipment, 9.5)
        self.assertTrue(reading.is_excursion)
        self.assertFalse(reading.is_hold)
        self.assertEqual(shipment.alert_count, 1)
        self.assertFalse(shipment.excursion_count)
        self.assertFalse(shipment.excursion_decision)
        self.assertEqual(shipment.state, 'dispatched')

    def test_reading_belongs_to_the_logger_delivery(self):
        self.box_type.sudo().qualified_class_ids += self.frozen_class
        plasma = self.env['product.product'].sudo().create({
            'name': 'Test Plasma', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': self.frozen_class.id})
        self._released_stock(plasma, 'PLS-B', 10)
        cold = self._delivery([(self.cold, 5)])
        frozen = self._delivery([(plasma, 5)])
        shipment = self._dispatched(self._created_shipment(cold | frozen))
        frozen_delivery = shipment.delivery_ids.filtered(lambda d: d.picking_id == frozen)
        logger = frozen_delivery.logger_ids
        self.assertEqual(len(logger), 1)
        reading = self._record(shipment, -10.0, logger=logger)
        self.assertEqual(reading.delivery_id, frozen_delivery)
        self.assertTrue(reading.is_hold, 'plasma has no own range: its class range applies')
        self.assertEqual(shipment.held_line_ids.product_id, plasma)
        with self.assertRaisesRegex(ValidationError, 'choose the logger'):
            self._record(shipment, 5.0)

    def test_temperature_correction_after_dispatch_is_qa_only(self):
        shipment = self._dispatched(self._cold_shipment())
        reading = shipment.temperature_ids[:1]
        with self.assertRaisesRegex(AccessError, 'corrected by QA only'):
            reading.temperature = 4.0
        reading.with_user(self.qa_user).temperature = 4.0
        self.assertEqual(reading.temperature, 4.0)
        self.assertIn('corrected by', shipment.message_ids[:1].body)
        with self.assertRaisesRegex(UserError, 'cannot be deleted'):
            reading.sudo().unlink()

    # ------------------------------------------------------------------
    # Cold boxes and loggers per delivery
    # ------------------------------------------------------------------
    def test_pharma_admin_builds_and_splits_shipments(self):
        """Pharma Admin (QA + settings, not the User role) builds, extends and
        splits shipments like a User: the wizards and buttons are theirs too."""
        admin = self.env['res.users'].sudo().create({
            'name': 'Pharma Admin', 'login': 'pharma_test_admin_role',
            'group_ids': [Command.link(self.env.ref('pharmaceutical_base.group_pharma_role_admin').id),
                          Command.link(self.env.ref('stock.group_stock_user').id)]})
        self.assertFalse(admin.has_group('pharmaceutical_base.group_pharma_role_user'))
        self.env = self.env(context=dict(self.env.context, pharma_no_auto_shipment=True))
        first = self._delivery([(self.ambient, 5)])
        second = self._delivery([(self.cold, 5)])
        action = first.with_user(admin).action_create_shipment()
        shipment = self.env['pharma.shipment'].browse(action['res_id'])
        wizard_action = shipment.with_user(admin).action_add_deliveries()
        self.env['pharma.shipment.add.deliveries'].with_user(admin).browse(
            wizard_action['res_id']).action_add()
        self.assertEqual(shipment.delivery_ids.picking_id, first | second)
        split = shipment.with_user(admin).action_open_split()
        wizard = self.env['pharma.shipment.split'].with_user(admin).browse(split['res_id'])
        wizard.line_ids.filtered(lambda line: line.picking_id == second).move = True
        wizard.action_split()
        self.assertEqual(shipment.delivery_ids.picking_id, first)
        self.assertEqual(second.pharma_shipment_id.split_from_id, shipment)
        groups = self.env.ref('pharma_dispatch.action_picking_create_shipment').sudo().group_ids
        self.assertIn(self.env.ref('pharmaceutical_base.group_pharma_role_admin'), groups)

    def test_cold_delivery_needs_qualified_cold_box(self):
        carton = self._delivery([(self.cold, 5)], box_type=self.carton_type)
        shipment = self._created_shipment(carton)
        self.assertIn('is not a cold box', shipment.ready_issues)
        self.assertIn(self.carton_type.name, shipment.ready_issues)
        # Put in Pack without choosing a type: the package itself is named.
        package = carton.move_line_ids.result_package_id
        package.package_type_id = False
        shipment.invalidate_recordset(['ready_issues'])
        self.assertIn('%s cannot carry' % package.name, shipment.ready_issues)
        self.assertIn('no package type', shipment.ready_issues)
        package.package_type_id = self.carton_type
        unqualified = self.env['stock.package.type'].sudo().create(
            {'name': 'Frozen-only Box', 'is_cold_box': True,
             'qualified_class_ids': [Command.set(self.frozen_class.ids)]})
        boxed = self._delivery([(self.cold, 5)], box_type=unqualified)
        shipment = self._created_shipment(boxed)
        self.assertIn('not qualified for class', shipment.ready_issues)
        self._loaded(shipment, ready_error='not qualified for class')
        self._pass_checklist(shipment)
        with self.assertRaisesRegex(UserError, 'not qualified for class'):
            shipment.action_dispatch()

    def test_cold_delivery_logger_is_optional(self):
        picking = self._delivery([(self.cold, 10)], pack=False)
        lines = picking.move_line_ids
        boxes = self.env['stock.package'].create([
            {'package_type_id': self.box_type.id} for _i in range(2)])
        lines.result_package_id = boxes[0]
        if len(lines) == 1:
            lines.quantity = 5
            picking.move_ids.move_line_ids = [Command.create({
                'product_id': self.cold.id, 'lot_id': lines.lot_id.id, 'quantity': 5,
                'location_id': self.stock.id, 'location_dest_id': self.customers.id,
                'picking_id': picking.id, 'result_package_id': boxes[1].id})]
        shipment = self._created_shipment(picking)
        self.assertEqual(len(shipment.delivery_ids.cold_box_ids), 2)
        self._loaded(shipment, loggers=False)
        self._pass_checklist(shipment)
        # Loggers are optional: two cold boxes leave with one logger, or none.
        shipment.delivery_ids.logger_ids = self.logger
        shipment.delivery_ids.logger_ids = False
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')
        self.assertFalse(shipment.logger_ids)
        with self.assertRaisesRegex(UserError, 'fixed when it was dispatched'):
            shipment.delivery_ids.logger_ids = self.logger

    def test_logger_rides_one_vehicle(self):
        self._dispatched(self._cold_shipment())
        second = self._cold_shipment()
        self._ready_to_dispatch(second, driver_ids=[Command.set(self.driver_3.ids)])
        self.assertEqual(second.logger_ids, self.logger)
        with self.assertRaisesRegex(UserError, 'still travelling'):
            second.action_dispatch()

    # ------------------------------------------------------------------
    # What users cannot forge
    # ------------------------------------------------------------------
    def test_shipment_status_and_decisions_set_by_buttons_only(self):
        shipment = self._created_shipment()
        for vals in ({'state': 'delivered'}, {'dispatch_date': '2030-01-01 00:00:00'},
                     {'challan_number': 'DC/99-00/00001'}, {'auto_created': True}):
            with self.assertRaisesRegex(AccessError, 'set by its buttons'):
                shipment.write(vals)
        with self.assertRaisesRegex(AccessError, 'set by its buttons'):
            self.env['pharma.shipment'].create({'partner_id': self.customer.id, 'state': 'ready'})
        on_hold = self._dispatched(self._cold_shipment())
        self._record(on_hold, 12.0)
        self.assertEqual(on_hold.excursion_decision, 'pending')
        with self.assertRaisesRegex(AccessError, 'set by its buttons'):
            on_hold.write({'excursion_reviewed_count': on_hold.excursion_count})
        with self.assertRaisesRegex(AccessError, 'Only QA'):
            on_hold.excursion_review_note = 'Looks fine to me'
        on_hold.with_user(self.qa_user).excursion_review_note = 'Within stability data'
        # A context key from the client does not unlock the dispatch record.
        with self.assertRaisesRegex(UserError, 'has been dispatched'):
            on_hold.with_context(pharma_shipment_dispatching=True).vehicle_number = 'XX-1'

    def test_shipment_lines_follow_their_delivery(self):
        shipment = self._created_shipment()
        line = shipment.line_ids
        with self.assertRaisesRegex(UserError, 'follow the packed lines'):
            line.price_unit = 1.0
        with self.assertRaisesRegex(UserError, 'follow the packed lines'):
            line.unlink()
        with self.assertRaisesRegex(UserError, 'follow the packed lines'):
            self.env['pharma.shipment.line'].create({
                'shipment_id': shipment.id, 'delivery_id': shipment.delivery_ids.id,
                'move_line_id': line.move_line_id.id})

    def test_checklist_result_set_by_buttons_only(self):
        shipment = self._loaded(self._cold_shipment())
        with self.assertRaisesRegex(UserError, 'from its shipment'):
            self.env['pharma.dispatch.checklist'].create({
                'shipment_id': shipment.id, 'vehicle_number': self.VEHICLE})
        checklist = self._start(shipment)
        with self.assertRaisesRegex(AccessError, 'set by Complete and QA Override'):
            checklist.write({'state': 'passed'})
        with self.assertRaisesRegex(AccessError, 'set by Complete and QA Override'):
            checklist.write({'overridden': True})
        with self.assertRaisesRegex(UserError, 'come from the checklist template'):
            self.env['pharma.dispatch.checklist.line'].create({
                'checklist_id': checklist.id, 'section': 'vehicle', 'name': 'Extra',
                'check_type': 'yes_no', 'severity': 'minor'})
        self._answer(checklist)
        checklist.action_complete()
        with self.assertRaisesRegex(UserError, 'completed checklist cannot change'):
            checklist.line_ids[:1].answer = 'no'
        with self.assertRaisesRegex(UserError, 'vehicle of a completed checklist'):
            checklist.vehicle_number = 'OTHER-1'

    def test_checklist_rules_cannot_be_edited_to_pass_a_check(self):
        """Only the answers of a check are the user's: severity, limits, type,
        photo rule, result and checklist come from the template."""
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        Line = self.env['pharma.dispatch.checklist.line']
        critical = checklist.line_ids.filtered(
            lambda entry: entry.severity == 'critical' and entry.check_type == 'yes_no')[:1]
        reading = checklist.line_ids.filtered(lambda entry: entry.check_type == 'numeric')[:1]
        photo = checklist.line_ids.filtered('photo_required')[:1]
        self.assertTrue(critical and reading and photo)
        other = self.env['pharma.dispatch.checklist'].sudo().create({
            'shipment_id': shipment.id, 'vehicle_number': 'OTHER-1'}).sudo(False)
        for line, vals in (
                (critical, {'severity': 'minor'}),
                (critical, {'check_type': 'text'}),
                (critical, {'result': 'pass'}),
                (critical, {'checklist_id': other.id}),
                (critical, {'name': 'Renamed'}),
                (reading, {'min_value': -100.0}),
                (reading, {'max_value': 100.0}),
                (reading, {'storage_class_id': self.ambient_class.id}),
                (reading, {'log_temperature': False}),
                (photo, {'photo_required': False})):
            with self.subTest(field=next(iter(vals))), \
                    self.assertRaisesRegex(AccessError, 'come from the checklist template'):
                line.write(vals)
        # Through the checklist's one2many too.
        with self.assertRaisesRegex(AccessError, 'come from the checklist template'):
            checklist.write({'line_ids': [Command.update(critical.id, {'severity': 'minor'})]})
        with self.assertRaisesRegex(AccessError, 'come from the checklist template'):
            other.write({'line_ids': [Command.link(critical.id)]})
        self.assertEqual(critical.checklist_id, checklist)
        self.assertEqual(critical.severity, 'critical')
        # A failed critical check still rejects the vehicle.
        self._answer(checklist, failing=(critical.name,))
        self.assertEqual(critical.result, 'fail')
        checklist.action_complete()
        self.assertEqual(checklist.state, 'rejected')
        self.assertFalse(Line.search_count([('checklist_id', '=', checklist.id),
                                            ('result', '=', 'pending')]))

    def test_checklist_answers_stay_editable(self):
        shipment = self._loaded(self._cold_shipment())
        checklist = self._start(shipment)
        reading = checklist.line_ids.filtered(lambda line: line.check_type == 'numeric')[:1]
        reading.write({'value_numeric': 99.0, 'remarks': 'Door open'})
        self.assertEqual(reading.result, 'fail')
        reading.write({'value_numeric': reading.min_value, 'value_entered': True})
        self.assertEqual(reading.result, 'pass')

    def test_contract_status_set_by_buttons_only(self):
        contract = self.env['pharma.transport.contract'].with_user(self.qa_user).create({
            'transporter_id': self.carrier.id, 'date_start': '2026-01-01',
            'date_end': '2099-12-31', 'service_ambient': True})
        with self.assertRaisesRegex(AccessError, 'set by Activate, Terminate'):
            contract.state = 'active'
        with self.assertRaisesRegex(AccessError, 'set by Activate, Terminate'):
            self.env['pharma.transport.contract'].with_user(self.qa_user).create({
                'transporter_id': self.carrier.id, 'date_start': '2026-01-01',
                'date_end': '2099-12-31', 'state': 'active'})
        wizard = self.env['pharma.transport.contract.terminate'].with_user(self.qa_user).create(
            {'contract_ids': [Command.set(contract.ids)], 'reason': 'Never started'})
        with self.assertRaisesRegex(UserError, 'Only active contracts'):
            wizard.action_confirm()

    def test_temperature_classes_are_configured_by_administrators(self):
        with self.assertRaises(AccessError):
            self.env['stock.storage.category'].create({
                'name': 'Operator Class',
                'pharma_temp_min': 0.0, 'pharma_temp_max': 4.0})
