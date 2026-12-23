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
import base64
from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.cold_chain_tools import qa_disposition
from .common import PharmaColdChainCommon


@tagged('post_install', '-at_install')
class TestColdChainStock(PharmaColdChainCommon):
    """Temperature Hold stock moves, transit shipments, QA disposition and deviations."""

    def _qty(self, location, lot, product=None):
        return self.env['stock.quant']._get_available_quantity(
            product or self.vaccine, location, lot_id=lot)

    def _storage_excursion(self, start=None, peak=12.0):
        """Breach Cold Room A for 20 minutes and return the opened excursion."""
        start = start or datetime.now() - timedelta(hours=1)
        self._reading(peak, start)
        self._reading(peak + 0.5, start + timedelta(minutes=20))
        return self.monitoring_point.open_excursion_id

    def test_01_missing_hold_location_and_hold_area_wizard(self):
        """Without any hold area the excursion asks for one; the wizard creates it and quarantines."""
        self.env.company.pharma_temperature_hold_location_id = False
        self.cold_storage_cat.pharma_hold_location_id = False
        self.env['stock.location'].search([
            ('pharma_is_temperature_hold', '=', True),
        ]).write({'pharma_is_temperature_hold': False})
        lot = self._approved_lot('LOT-NO-HOLD', self.cold_room_loc, 10.0)

        excursion = self._storage_excursion()
        self.assertTrue(excursion.needs_hold_location)
        self.assertFalse(excursion.hold_line_ids)
        self.assertEqual(self._qty(self.cold_room_loc, lot), 10.0)
        action = excursion.action_quarantine_affected_stock()
        self.assertEqual(action['res_model'], 'pharma.cold.hold.location.wizard')
        self.assertEqual(action['context'], {'default_excursion_id': excursion.id})

        Wizard = self.env['pharma.cold.hold.location.wizard']
        with self.assertRaises(UserError):
            Wizard.create({'excursion_id': excursion.id, 'mode': 'select'}).action_apply_hold_location()
        Wizard.create({
            'excursion_id': excursion.id, 'mode': 'create', 'new_location_name': 'Emergency Hold',
        }).action_apply_hold_location()
        new_hold = self.env.company.pharma_temperature_hold_location_id
        self.assertEqual(new_hold.name, 'Emergency Hold')
        self.assertTrue(new_hold.pharma_is_temperature_hold)
        self.assertFalse(excursion.needs_hold_location)
        self.assertEqual(excursion.hold_lines_count, 1)
        self.assertEqual(self._qty(new_hold, lot), 10.0)
        self.assertEqual(self._qty(self.cold_room_loc, lot), 0.0)

    def test_02_quarantine_scope_skips_other_classes_and_untracked(self):
        """Only lots in the breached storage class are held; sublocations of another class stay."""
        crt_cat = self.env['stock.storage.category'].create({
            'name': 'CRT Shelf Class', 'pharma_temp_min': 15.0, 'pharma_temp_max': 25.0,
        })
        crt_shelf = self.env['stock.location'].create({
            'name': 'CRT Shelf', 'location_id': self.cold_room_loc.id,
            'usage': 'internal', 'storage_category_id': crt_cat.id,
        })
        room_lot = self._approved_lot('LOT-ROOM', self.cold_room_loc, 6.0)
        shelf_lot = self._approved_lot('LOT-SHELF', crt_shelf, 4.0)
        loose_tmpl = self.env['product.template'].create({
            'name': 'Loose Insulin Pens', 'is_storable': True,
            'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0,
        })
        loose = loose_tmpl.product_variant_id
        self.env['stock.quant']._update_available_quantity(loose, self.cold_room_loc, 3.0)

        excursion = self._storage_excursion()
        self.assertEqual(excursion.hold_line_ids.lot_id, room_lot)
        self.assertEqual(self._qty(self.hold_loc, room_lot), 6.0)
        self.assertEqual(self._qty(crt_shelf, shelf_lot), 4.0)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(loose, self.cold_room_loc), 3.0)
        # The same lot/location is not held twice.
        excursion._quarantine_lot_to_hold(self.vaccine, room_lot, 6.0, self.cold_room_loc)
        self.assertEqual(len(excursion.hold_line_ids), 1)
        hold_line = excursion.hold_line_ids
        self.assertEqual(hold_line.display_name, f"{excursion.name} - LOT-ROOM")
        self.assertEqual(hold_line.hold_picking_id.state, 'done')

    def test_03_excursion_product_violation_and_mkt(self):
        """Violation checks both bounds; MKT falls back to the peak without readings."""
        excursion = self.env['pharma.cold.excursion'].create({
            'point_id': self.monitoring_point.id,
            'started_on': fields.Datetime.now(),
            'max_temp': 5.0,
            'min_temp': 0.0,
        })
        self.assertTrue(excursion.name.startswith('EXC') or excursion.name != 'New')
        self.assertTrue(excursion._is_product_temp_violated(self.vaccine))
        self.assertFalse(excursion._is_product_temp_violated(self.paracetamol))
        excursion.min_temp = 3.0
        self.assertFalse(excursion._is_product_temp_violated(self.vaccine))
        self.assertEqual(excursion.mkt_temp, 5.0)
        self.assertEqual(excursion.hold_lines_count, 0)

    def test_04_deviation_link_and_views(self):
        """The excursion raises one deviation and opens it; destruction transfers list is empty."""
        excursion = self.env['pharma.cold.excursion'].create({
            'point_id': self.monitoring_point.id,
            'started_on': fields.Datetime.now(),
            'max_temp': 11.0,
            'min_temp': 9.0,
        })
        self.assertEqual(excursion.action_view_deviation(), {'type': 'ir.actions.act_window_close'})
        excursion.action_open_deviation()
        deviation = excursion.deviation_id
        self.assertTrue(deviation)
        self.assertEqual(deviation.cold_excursion_id, excursion)
        self.assertEqual(excursion.state, 'under_investigation')
        excursion.action_open_deviation()
        self.assertEqual(
            self.env['pharma.deviation'].search_count([('cold_excursion_id', '=', excursion.id)]), 1)
        action = excursion.action_view_deviation()
        self.assertEqual(action['res_id'], deviation.id)
        action = excursion.action_view_destruction_pickings()
        self.assertEqual(action['domain'], [('id', 'in', [])])
        self.assertEqual(action['view_mode'], 'list,form')

    def test_05_qa_disposition_without_held_stock(self):
        """QA release/reject on an excursion without stock updates state and the linked shipment."""
        picking = self._cold_delivery(1)
        Excursion = self.env['pharma.cold.excursion']
        vals = {
            'point_id': self.monitoring_point.id,
            'picking_id': picking.id,
            'scope': 'transit',
            'started_on': fields.Datetime.now(),
            'max_temp': 10.0,
            'min_temp': 9.0,
            'state': 'under_investigation',
        }
        released = Excursion.create(vals)
        with self.assertRaises(UserError):
            released.with_user(self.qa_only).action_qa_release()
        released.stability_note = 'Within stability data.'
        released.with_user(self.qa_stock).action_qa_release()
        self.assertEqual(released.state, 'released')
        self.assertEqual(released.disposition, 'release')
        self.assertEqual(picking.pharma_transit_state, 'delivered_verified')

        rejected = Excursion.create(vals)
        with self.assertRaises(UserError):
            rejected.with_user(self.qa_only).action_qa_reject()
        rejected.stability_note = 'Out of stability data.'
        rejected_loc = self.env.company.pharma_rejected_location_id
        self.env.company.pharma_rejected_location_id = False
        with self.assertRaises(UserError):
            rejected.with_user(self.qa_only).action_qa_reject()
        self.env.company.pharma_rejected_location_id = rejected_loc
        rejected.with_user(self.qa_stock).action_qa_reject()
        self.assertEqual(rejected.state, 'rejected')
        self.assertEqual(rejected.disposition, 'reject')
        self.assertTrue(rejected.has_rejected_stock)
        self.assertIn('REJECTED', picking.message_ids[0].body)
        with self.assertRaises(AccessError):
            rejected.with_user(self.operator).action_qa_release()

    def test_06_hold_line_disposition_guards(self):
        """Per-line QA disposition checks role, note, state and Rejected Location."""
        lot = self._approved_lot('LOT-GUARD', self.cold_room_loc, 5.0)
        excursion = self._storage_excursion()
        line = excursion.hold_line_ids
        with self.assertRaises(AccessError):
            line.with_user(self.operator).action_qa_release()
        with self.assertRaises(UserError):
            line.with_user(self.qa_only).action_qa_release()
        excursion.stability_note = 'Line by line review.'
        self.env.company.pharma_rejected_location_id = False
        with self.assertRaises(UserError):
            line.with_user(self.qa_only).action_qa_reject()
        line.with_user(self.qa_only).action_qa_release()
        self.assertEqual(line.state, 'released')
        self.assertEqual(self._qty(self.cold_room_loc, lot), 5.0)
        self.assertEqual(excursion.state, 'released')
        with self.assertRaises(UserError):
            line.with_user(self.qa_only).action_qa_release()

    def test_07_hold_line_move_line_values(self):
        """Move line values take existing quants first and add the uncovered remainder."""
        lot = self._approved_lot('LOT-PARTIAL', self.cold_room_loc, 4.0)
        excursion = self.env['pharma.cold.excursion'].create({
            'point_id': self.monitoring_point.id,
            'started_on': fields.Datetime.now(),
        })
        line = self.env['pharma.cold.hold.line'].create({
            'excursion_id': excursion.id,
            'product_id': self.vaccine.id,
            'lot_id': lot.id,
            'quantity': 10.0,
            'source_location_id': self.cold_room_loc.id,
            'hold_location_id': self.hold_loc.id,
        })
        self.assertFalse(line._select_source_quants(self.stock_loc))
        vals = line._prepare_move_line_vals_from_quants(
            self.env['stock.move'], self.env['stock.picking'],
            self.cold_room_loc, self.hold_loc, self.env.company,
        )
        self.assertEqual([v['quantity'] for v in vals], [4.0, 6.0])
        self.assertTrue(all(v['lot_id'] == lot.id for v in vals))

    def test_08_transit_excursion_holds_shipment_stock(self):
        """A transit excursion unreserves and holds the shipment lot; QA release verifies the shipment."""
        lot = self._approved_lot('LOT-TRANSIT', self.stock_loc, 10.0)
        picking = self._cold_delivery(6)
        self.assertEqual(picking.move_line_ids.lot_id, lot)
        picking.action_start_transit_logger()
        self.assertEqual(picking.pharma_transit_state, 'logger_started')

        t0 = datetime.now() - timedelta(minutes=30)
        self._reading(12.0, t0, point=False, picking_id=picking.id)
        self._reading(13.0, t0 + timedelta(minutes=20), point=False, picking_id=picking.id)
        excursion = picking.pharma_excursion_ids
        self.assertEqual(len(excursion), 1)
        self.assertEqual(excursion.scope, 'transit')
        self.assertEqual(excursion.deviation_id.stage, 'transport')
        self.assertEqual(picking.pharma_transit_state, 'excursion_hold')
        self.assertEqual(excursion.hold_line_ids.quantity, 6.0)
        self.assertEqual(excursion.hold_line_ids.source_location_id, self.stock_loc)
        self.assertEqual(picking.move_ids.quantity, 0.0)
        self.assertEqual(self._qty(self.hold_loc, lot), 6.0)
        self.assertEqual(self._qty(self.stock_loc, lot), 4.0)

        # A worse peak keeps the shipment on hold.
        self._reading(15.0, t0 + timedelta(minutes=25), point=False, picking_id=picking.id)
        self.assertEqual(excursion.max_temp, 15.0)
        self.assertEqual(picking.pharma_transit_state, 'excursion_hold')
        with self.assertRaisesRegex(UserError, 'ON HOLD'):
            picking.button_validate()

        excursion.stability_note = 'Stable at 15°C for 30 minutes.'
        excursion.hold_line_ids.with_user(self.qa_stock).action_qa_release()
        self.assertEqual(excursion.state, 'released')
        self.assertEqual(picking.pharma_transit_state, 'delivered_verified')
        self.assertEqual(self._qty(self.hold_loc, lot), 0.0)
        on_hand = self.env['stock.quant']._gather(self.vaccine, self.stock_loc, lot_id=lot, strict=True)
        self.assertEqual(sum(on_hand.mapped('quantity')), 10.0)

    def test_09_transit_state_summary_and_actions(self):
        """Transit status follows logger/readings; summary and shipment actions are scoped to the transfer."""
        lot = self._approved_lot('LOT-SUMMARY', self.stock_loc, 5.0)
        plain = self._cold_delivery(1, product=self.paracetamol)
        self.assertFalse(plain.pharma_is_cold_chain)
        self.assertEqual(plain.pharma_transit_state, 'not_required')

        picking = self._cold_delivery(2, logger=False)
        self.assertTrue(picking.pharma_is_cold_chain)
        with self.assertRaises(UserError):
            picking.action_start_transit_logger()
        picking.pharma_temp_logger_id = self.logger_calibrated
        self.assertEqual(picking.pharma_transit_state, 'pending_logger')
        picking.action_start_transit_logger()
        self.assertEqual(picking.pharma_transit_state, 'logger_started')
        self.assertEqual(picking.pharma_transit_min_temp, 0.0)
        self._reading(4.0, point=False, picking_id=picking.id)
        self._reading(6.0, point=False, picking_id=picking.id)
        self.assertEqual(picking.pharma_transit_state, 'delivered_verified')
        self.assertEqual(picking.pharma_reading_count, 2)
        self.assertEqual(picking.pharma_transit_min_temp, 4.0)
        self.assertEqual(picking.pharma_transit_max_temp, 6.0)
        self.assertTrue(4.0 < picking.pharma_transit_mkt < 6.0)
        Picking = self.env['stock.picking']
        self.assertEqual(Picking._calculate_haynes_mkt([]), 0.0)
        self.assertEqual(Picking._calculate_haynes_mkt([-300.0]), 0.0)

        action = picking.action_stop_transit_logger()
        self.assertEqual(action['res_model'], 'pharma.cold.reading.import.wizard')
        self.assertEqual(action['context']['default_picking_id'], picking.id)
        point = self.env['pharma.cold.monitoring.point'].browse(action['context']['default_point_id'])
        self.assertEqual(point.picking_id, picking)
        action = picking.action_view_transit_readings()
        self.assertEqual(action['domain'], [('picking_id', '=', picking.id)])
        self.assertNotIn('create', action['context'])
        action = picking.action_view_transit_excursions()
        self.assertEqual(action['domain'], [('picking_id', '=', picking.id)])
        action = picking.action_view_batch_cold_chain_history()
        self.assertEqual(action['domain'], [('hold_line_ids.lot_id', 'in', lot.ids)])
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        report = picking.action_print_shipment_cold_chain_report()
        self.assertEqual(report['type'], 'ir.actions.report')
        self.assertEqual(report['report_name'], 'pharma_cold_chain.report_cold_chain_shipment')

        picking.action_cancel()
        with self.assertRaises(UserError):
            picking.action_start_transit_logger()
        with self.assertRaises(UserError):
            picking.action_stop_transit_logger()
        action = picking.action_view_transit_readings()
        self.assertFalse(action['context']['create'])

    def test_10_existing_transit_point_is_completed(self):
        """An existing TRN point is linked to the transfer, its logger and storage class."""
        picking = self._cold_delivery(1)
        point = self.env['pharma.cold.monitoring.point'].create({
            'name': 'Pre-registered Van', 'code': f"TRN-{picking.id}", 'point_type': 'transit',
        })
        self.assertFalse(point.storage_category_id)
        found = picking._get_or_create_transit_monitoring_point()
        self.assertEqual(found, point)
        self.assertEqual(point.picking_id, picking)
        self.assertEqual(point.logger_id, self.logger_calibrated)
        self.assertEqual(point.storage_category_id, self.cold_storage_cat)

    def test_11_put_in_pack_warning_and_logger_stop(self):
        """Out-of-range and gap readings raise the warning wizard; confirming packs and stops the logger."""
        self._approved_lot('LOT-PACK', self.stock_loc, 3.0)
        picking = self._cold_delivery(3)
        self.assertFalse(self.env['stock.picking']._analyze_transit_readings(picking))
        picking.action_start_transit_logger()
        now = datetime.now()
        self._reading(5.0, now - timedelta(minutes=60), point=False, picking_id=picking.id)
        self._reading(9.0, now - timedelta(minutes=10), point=False, picking_id=picking.id)
        self.assertFalse(picking.pharma_excursion_ids)

        action = picking.action_put_in_pack()
        self.assertEqual(action['res_model'], 'pharma.cold.transit.warning.wizard')
        wizard = self.env['pharma.cold.transit.warning.wizard'].browse(action['res_id'])
        self.assertIn('Out-of-Range', wizard.warning_message)
        self.assertIn('Interval Gaps', wizard.warning_message)
        self.assertEqual(wizard.action_method, 'action_put_in_pack')
        wizard.action_confirm_validate()
        self.assertTrue(picking.move_line_ids.result_package_id)
        self.assertTrue(picking.pharma_logger_stop_time)
        point = picking._get_or_create_transit_monitoring_point()
        self.assertEqual(point.transit_status, 'close')
        with self.assertRaises(UserError):
            self._reading(5.0, point=False, picking_id=picking.id)

    def test_12_logger_file_upload_for_shipment(self):
        """Uploading the transit logger file records readings on the shipment and verifies it."""
        self._approved_lot('LOT-UPLOAD', self.stock_loc, 2.0)
        picking = self._cold_delivery(2)
        picking.action_start_transit_logger()
        ctx = picking.action_stop_transit_logger()['context']
        csv_data = b"Time,Temperature\n2026-11-30 08:00:00,4.0\n2026-11-30 08:15:00,5.0\n"
        wizard = self.env['pharma.cold.reading.import.wizard'].with_context(**ctx).create({
            'file': base64.b64encode(csv_data).decode(),
            'filename': 'van_logger.csv',
            'timezone': 'UTC',
        })
        result = wizard.action_import()
        self.assertEqual(result['params']['type'], 'success')
        self.assertEqual(picking.pharma_reading_count, 2)
        self.assertEqual(picking.pharma_transit_state, 'delivered_verified')
        self.assertEqual(set(picking.pharma_reading_ids.mapped('origin')), {'file'})

    def test_13_hold_stock_checks_on_transfers(self):
        """Transfers cannot ship from hold areas or held lots; QA disposition skips class checks."""
        held_lot = self._approved_lot('LOT-HELD', self.cold_room_loc, 5.0)
        excursion = self._storage_excursion()
        self.assertEqual(excursion.hold_line_ids.lot_id, held_lot)
        Picking = self.env['stock.picking']

        picking = Picking.create({
            'picking_type_id': self.env.ref('stock.picking_type_internal').id,
            'location_id': self.stock_loc.location_id.id,
            'location_dest_id': self.road_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 1,
                'location_id': self.stock_loc.location_id.id,
                'location_dest_id': self.road_loc.id,
            })],
        })
        picking.action_confirm()
        move_line = self.env['stock.move.line'].create({
            'move_id': picking.move_ids.id,
            'picking_id': picking.id,
            'product_id': self.vaccine.id,
            'lot_id': held_lot.id,
            'quantity': 1.0,
            'location_id': self.hold_loc.id,
            'location_dest_id': self.road_loc.id,
        })
        with self.assertRaisesRegex(UserError, 'Temperature Hold location'):
            Picking._check_temperature_hold_stock(picking)
        move_line.location_id = self.cold_room_loc
        with self.assertRaisesRegex(UserError, 'currently on Temperature Hold'):
            Picking._check_temperature_hold_stock(picking)

        # A move from the warehouse view with a line taken from the hold area is refused.
        move_line.write({'location_id': self.hold_loc.id, 'picked': True})
        with self.assertRaisesRegex(UserError, 'outside QA disposition'):
            picking.move_ids._action_done()

        # Storage class check ignores hold destinations, non-internal places and QA moves.
        move_line.location_dest_id = self.hold_loc
        self.assertIsNone(Picking._check_pharma_storage_class(picking))
        move_line.location_dest_id = self.road_loc
        self.assertIsNone(Picking._check_pharma_storage_class(picking))
        move_line.location_dest_id = self.rejected_loc
        with self.assertRaises(UserError):
            Picking._check_pharma_storage_class(picking)
        with qa_disposition():
            self.assertIsNone(Picking._check_pharma_storage_class(picking))

    def test_14_move_availability_excludes_hold_area(self):
        """Move availability ignores Temperature Hold stock except for QA disposition moves."""
        lot = self._approved_lot('LOT-AVAIL', self.stock_loc, 3.0)
        self.env['stock.quant']._update_available_quantity(self.vaccine, self.hold_loc, 7.0, lot_id=lot)
        move = self.env['stock.move'].create({
            'product_id': self.vaccine.id,
            'product_uom_qty': 1,
            'location_id': self.stock_loc.location_id.id,
            'location_dest_id': self.road_loc.id,
        })
        self.assertEqual(move._get_available_quantity(move.location_id, lot_id=lot), 3.0)
        with qa_disposition():
            self.assertEqual(move._get_available_quantity(move.location_id, lot_id=lot), 10.0)

    def test_15_qa_disposition_validates_internal_transfer(self):
        """Within QA disposition, button_validate skips the cold chain gate and completes the transfer."""
        lot = self._approved_lot('LOT-QA-MOVE', self.stock_loc, 2.0)
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.env.ref('stock.picking_type_internal').id,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.cold_room_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 2,
                'location_id': self.stock_loc.id,
                'location_dest_id': self.cold_room_loc.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.picked = True
        with qa_disposition():
            picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(self._qty(self.cold_room_loc, lot), 2.0)

    def test_16_deviation_close_releases_excursion(self):
        """Closing the excursion deviation as Release returns the held stock to the cold room."""
        lot = self._approved_lot('LOT-DEV-REL', self.cold_room_loc, 8.0)
        excursion = self._storage_excursion()
        deviation = excursion.deviation_id
        deviation.with_user(self.qa_only).action_investigate()
        capa = deviation.capa_ids.with_user(self.qa_only)
        capa.write({'action_plan': 'Replace door seal', 'effectiveness_conclusion': 'No recurrence',
                    'root_cause': capa.root_cause or 'Worn door seal'})
        capa.action_start()
        capa.action_verify()
        capa.action_close()
        deviation.write({'disposition': 'release', 'root_cause': 'Door left open'})
        deviation.with_user(self.qa_stock).action_close()
        self.assertEqual(deviation.status, 'closed')
        self.assertEqual(excursion.state, 'released')
        self.assertEqual(excursion.stability_note, 'Door left open')
        self.assertEqual(self._qty(self.cold_room_loc, lot), 8.0)
        self.assertEqual(self._qty(self.hold_loc, lot), 0.0)

    def test_17_deviation_reject_disposes_only_held_units(self):
        """Rejecting a cold deviation moves only held units; other deviations use the base disposal."""
        lot = self._approved_lot('LOT-DEV-REJ', self.cold_room_loc, 5.0)
        self.env['stock.quant']._update_available_quantity(self.vaccine, self.stock_loc, 3.0, lot_id=lot)
        excursion = self._storage_excursion()
        excursion.stability_note = 'Exceeded stability budget.'
        excursion.deviation_id.with_user(self.qa_stock)._pharma_dispose_rejected_lot()
        self.assertEqual(excursion.state, 'rejected')
        self.assertEqual(self._qty(self.rejected_loc, lot), 5.0)
        self.assertEqual(self._qty(self.stock_loc, lot), 3.0)
        self.assertIn('Cold chain partial disposition', excursion.deviation_id.message_ids[0].body)

        plain = self.env['pharma.deviation'].create({
            'stage': 'storage', 'classification': 'minor', 'description': 'Label smudged',
        })
        self.assertIsNone(plain._pharma_dispose_rejected_lot())

    def _upload_logger_file(self, picking, name, rows):
        """Run the logger import wizard of the transfer with the given rows."""
        ctx = picking.action_stop_transit_logger()['context']
        csv_data = "Time,Temperature\n" + "\n".join(f"{time},{value}" for time, value in rows)
        wizard = self.env['pharma.cold.reading.import.wizard'].with_context(**ctx).create({
            'file': base64.b64encode(csv_data.encode()).decode(),
            'filename': name,
            'timezone': 'UTC',
        })
        return wizard.action_import()

    def test_18_second_file_clashing_readings_open_warning(self):
        """A second file with other temperatures at recorded times opens a warning first."""
        self._approved_lot('LOT-CLASH', self.stock_loc, 2.0)
        picking = self._cold_delivery(2)
        picking.action_start_transit_logger()
        self._upload_logger_file(picking, 'logger_a.csv', [
            ('2026-11-30 08:00:00', 5.0), ('2026-11-30 08:15:00', 5.5)])
        self.assertEqual(picking.pharma_reading_count, 2)

        # Same time, same value (cumulative export) plus one new time: no warning.
        result = self._upload_logger_file(picking, 'logger_a_cumulative.csv', [
            ('2026-11-30 08:15:00', 5.5), ('2026-11-30 08:30:00', 6.0)])
        self.assertEqual(result['params']['type'], 'success')
        self.assertEqual(picking.pharma_reading_count, 3)

        # Same time, other value: nothing is saved before the user confirms.
        action = self._upload_logger_file(picking, 'logger_b.csv', [
            ('2026-11-30 08:15:00', 14.0), ('2026-11-30 08:30:00', 6.0),
            ('2026-11-30 08:45:00', 5.0)])
        self.assertEqual(action['res_model'], 'pharma.cold.reading.clash.wizard')
        clash = self.env['pharma.cold.reading.clash.wizard'].browse(action['res_id'])
        self.assertEqual(picking.pharma_reading_count, 3)
        self.assertEqual(clash.new_count, 1)
        self.assertEqual(len(clash.line_ids), 1)
        self.assertEqual(clash.line_ids.existing_value, 5.5)
        self.assertEqual(clash.line_ids.new_value, 14.0)
        self.assertTrue(clash.line_ids.is_out_of_range)
        self.assertTrue(clash.has_out_of_range)

        # Import Anyway: the new time is added, the recorded value is kept,
        # the skipped reading is logged and QA review is requested.
        self.env.ref('pharmaceutical_base.group_pharma_qa_manager').user_ids |= self.env.user
        clash.action_import_anyway()
        self.assertEqual(picking.pharma_reading_count, 4)
        kept = picking.pharma_reading_ids.filtered(
            lambda r: r.read_on == datetime(2026, 11, 30, 8, 15))
        self.assertEqual(kept.value, 5.5)
        self.assertIn('skipped 14.00', picking.message_ids[0].body)
        self.assertIn('OUT OF RANGE', picking.message_ids[0].body)
        self.assertTrue(picking.activity_ids.filtered(
            lambda a: 'out-of-range' in (a.summary or '')))

    def test_19_clash_with_no_new_readings_only_logs(self):
        """When every clashing reading is already recorded, Import Anyway only logs it."""
        self._approved_lot('LOT-CLASH2', self.stock_loc, 2.0)
        picking = self._cold_delivery(2)
        picking.action_start_transit_logger()
        self._upload_logger_file(picking, 'logger_a.csv', [('2026-11-30 09:00:00', 5.0)])
        action = self._upload_logger_file(picking, 'logger_b.csv', [('2026-11-30 09:00:00', 6.0)])
        clash = self.env['pharma.cold.reading.clash.wizard'].browse(action['res_id'])
        self.assertEqual(clash.new_count, 0)
        self.assertFalse(clash.has_out_of_range)
        self.assertTrue(clash.action_import_anyway())
        self.assertEqual(picking.pharma_reading_count, 1)
        self.assertEqual(picking.pharma_reading_ids.value, 5.0)
        self.assertIn('imported anyway', picking.message_ids[0].body)
