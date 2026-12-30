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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from ..models.cold_chain_tools import skip_transit_warning
from .common import PharmaColdChainCommon


@tagged('post_install', '-at_install')
class TestColdChain(PharmaColdChainCommon):
    """Unit tests for Stage 3 Cold Chain Management."""

    def test_01_temperature_limits_and_override(self):
        """Storage class limits and product-level override resolution."""
        # 1. Product inherits storage class limits by default
        limits = self.vaccine._pharma_temp_limits()
        self.assertTrue(limits['is_cold_chain'])
        self.assertEqual(limits['temp_min'], 2.0)
        self.assertEqual(limits['temp_max'], 8.0)
        self.assertEqual(limits['excursion_minutes'], 15)

        # 2. Product-level limits
        self.vaccine_tmpl.write({
            'pharma_temp_min': -20.0,
            'pharma_temp_max': -10.0,
            'pharma_alert_min': -19.0,
            'pharma_alert_max': -11.0,
            'pharma_excursion_minutes': 30,
        })
        override_limits = self.vaccine._pharma_temp_limits()
        self.assertTrue(override_limits['is_cold_chain'])
        self.assertEqual(override_limits['temp_min'], -20.0)
        self.assertEqual(override_limits['temp_max'], -10.0)
        self.assertEqual(override_limits['excursion_minutes'], 30)

        # 3. Validation constraint: min > max raises error
        with self.assertRaises(ValidationError):
            self.vaccine_tmpl.write({
                'pharma_temp_min': 10.0,
                'pharma_temp_max': 5.0,
            })

    def test_02_logger_calibration_enforcement(self):
        """Overdue loggers are rejected; calibrated ones are accepted."""
        # Reading with calibrated logger succeeds
        reading = self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 4.5,
            'read_on': datetime.now(),
        })
        self.assertEqual(reading.status, 'in_range')
        self.assertEqual(reading.logger_calibration_state, 'ok')

        # Reading with overdue logger is refused
        with self.assertRaises(UserError):
            self.env['pharma.temperature.reading'].create({
                'point_id': self.monitoring_point.id,
                'logger_id': self.logger_overdue.id,
                'value': 4.5,
                'read_on': datetime.now(),
            })

    def test_03_reading_immutability(self):
        """GMP audit integrity: readings cannot be modified or deleted."""
        reading = self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 5.0,
            'read_on': datetime.now(),
        })
        with self.assertRaises(UserError):
            reading.write({'value': 3.0})

        with self.assertRaises(UserError):
            reading.unlink()

    def test_04_transient_spike_vs_excursion(self):
        """Short spike under tolerance duration is only logged; prolonged spike declares excursion."""
        now = datetime.now()

        # Step 1: Door opened, brief spike (8.5°C) at t=0
        reading_spike = self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 8.5,
            'read_on': now,
        })
        self.assertEqual(reading_spike.status, 'out_of_range')
        self.assertEqual(self.monitoring_point.state, 'warning')
        self.assertFalse(self.monitoring_point.open_excursion_id)

        # Step 2: Door closed, recovers at t=5 mins (under 15 min tolerance)
        reading_recover = self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 4.5,
            'read_on': now + timedelta(minutes=5),
        })
        self.assertEqual(reading_recover.status, 'in_range')
        self.assertEqual(self.monitoring_point.state, 'ok')
        self.assertFalse(self.monitoring_point.open_excursion_id)
        self.assertFalse(self.monitoring_point.out_since)

        # Step 3: Compressor failure, reading out at t=10 mins
        t_fail = now + timedelta(minutes=10)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 9.5,
            'read_on': t_fail,
        })
        self.assertEqual(self.monitoring_point.out_since, t_fail)

        # Still failing at t=30 mins (elapsed 20 mins > tolerance 15 mins)
        t_excursion = t_fail + timedelta(minutes=20)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 11.2,
            'read_on': t_excursion,
        })
        self.assertEqual(self.monitoring_point.state, 'excursion')
        excursion = self.monitoring_point.open_excursion_id
        self.assertTrue(excursion)
        self.assertEqual(excursion.max_temp, 11.2)
        self.assertEqual(excursion.state, 'under_investigation')
        self.assertTrue(excursion.deviation_id)
        self.assertEqual(excursion.deviation_id.stage, 'storage')

    def test_05_targeted_partial_stock_quarantine_and_qa_disposition(self):
        """Excursion moves only the affected stock in the location; QA decides release or reject."""
        # Create lot for vaccine
        lot_vaccine = self.env['stock.lot'].create({
            'name': 'BATCH-VAC-001',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot_vaccine.action_approve_lot()

        # Place 100 units in Cold Room A
        self.env['stock.quant']._update_available_quantity(
            self.vaccine, self.cold_room_loc, 100.0, lot_id=lot_vaccine
        )
        # Place 200 units of the same lot in WH/Stock (unaffected location)
        self.env['stock.quant']._update_available_quantity(
            self.vaccine, self.stock_loc, 200.0, lot_id=lot_vaccine
        )

        # Trigger excursion in Cold Room A
        t_start = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 12.0,
            'read_on': t_start,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 12.5,
            'read_on': t_start + timedelta(minutes=25),
        })

        excursion = self.monitoring_point.open_excursion_id
        self.assertTrue(excursion)
        self.assertEqual(len(excursion.hold_line_ids), 1)
        hold_line = excursion.hold_line_ids[0]
        self.assertEqual(hold_line.product_id, self.vaccine)
        self.assertEqual(hold_line.lot_id, lot_vaccine)
        self.assertEqual(hold_line.quantity, 100.0)
        self.assertEqual(hold_line.hold_location_id, self.hold_loc)

        # Verify stock quantities:
        # Cold Room A: 0
        # Hold Location: 100
        # WH/Stock: 200 (UNTOUCHED!)
        qty_cold = self.env['stock.quant']._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot_vaccine)
        qty_hold = self.env['stock.quant']._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot_vaccine)
        qty_stock = self.env['stock.quant']._get_available_quantity(self.vaccine, self.stock_loc, lot_id=lot_vaccine)
        self.assertEqual(qty_cold, 0.0)
        self.assertEqual(qty_hold, 100.0)
        self.assertEqual(qty_stock, 200.0)

        # QA Release Workflow:
        # Requires stability note
        with self.assertRaises(UserError):
            excursion.with_user(self.qa_only).action_qa_release()

        excursion.stability_note = "Accelerated stability test demonstrates vaccine stability at 12°C for up to 2 hours."
        excursion.with_user(self.qa_only).action_qa_release()

        self.assertEqual(excursion.state, 'released')
        self.assertEqual(hold_line.state, 'released')

        # Stock moved back to Cold Room A
        qty_cold_after = self.env['stock.quant']._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot_vaccine)
        qty_hold_after = self.env['stock.quant']._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot_vaccine)
        self.assertEqual(qty_cold_after, 100.0)
        self.assertEqual(qty_hold_after, 0.0)

    def test_06_transit_monitoring_and_shipment_hold(self):
        """Transit cold chain: logger assignment, in-transit reading, and excursion hold gating."""
        customer_loc = self.road_loc
        picking_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing')], limit=1)

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': customer_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 10,
                'location_id': self.stock_loc.id,
                'location_dest_id': customer_loc.id,
            })],
        })

        # 1. Computed cold chain flag
        self.assertTrue(picking.pharma_is_cold_chain)

        # Cannot validate cold chain movement without assigned logger
        with self.assertRaises(UserError):
            picking.button_validate()

        # 2. Cannot start logger without logger assignment
        with self.assertRaises(UserError):
            picking.action_start_transit_logger()

        # 3. Assign calibrated logger and start
        picking.pharma_temp_logger_id = self.logger_calibrated.id
        picking.action_start_transit_logger()
        self.assertTrue(picking.pharma_logger_start_time)

        # Cannot validate cold chain transfer with 0 transit temperature readings
        with self.assertRaises(UserError):
            picking.button_validate()

        # 4. Ingest an out-of-range transit reading that breaches tolerance
        transit_point = self.env['pharma.cold.monitoring.point'].create({
            'name': 'Refrigerated Van 01',
            'code': 'VAN-01',
            'point_type': 'transit',
            'logger_id': self.logger_calibrated.id,
            'storage_category_id': self.cold_storage_cat.id,
        })

        t0 = fields.Datetime.now() - timedelta(minutes=30)
        self.env['pharma.temperature.reading'].create({
            'point_id': transit_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 18.0,
            'read_on': t0,
            'picking_id': picking.id,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': transit_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 19.5,
            'read_on': t0 + timedelta(minutes=25),
            'picking_id': picking.id,
        })

        # Excursion opened and shipment has excursion count
        self.assertEqual(picking.pharma_excursion_count, 1)

        # 5. Validation gate: cannot validate shipment while on excursion hold
        with self.assertRaises(UserError):
            picking.button_validate()

    def test_07_batch_cumulative_excursion_budget_and_mkt(self):
        """Batch lifetime excursion budget tracking and Haynes MKT calculation."""
        lot = self.env['stock.lot'].create({
            'name': 'LOT-TEST-MKT-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })

        # Product template has 120 mins budget
        self.assertEqual(lot.pharma_excursion_budget_minutes, 120)
        self.assertFalse(lot.pharma_budget_exceeded)

        # Simulate excursion affecting this lot
        excursion = self.env['pharma.cold.excursion'].create({
            'point_id': self.monitoring_point.id,
            'scope': 'storage',
            'started_on': fields.Datetime.now() - timedelta(minutes=150),
            'ended_on': fields.Datetime.now(),
            'max_temp': 14.0,
            'min_temp': 9.0,
            'limit_min': 2.0,
            'limit_max': 8.0,
            'state': 'open',
        })
        self.env['pharma.cold.hold.line'].create({
            'excursion_id': excursion.id,
            'product_id': self.vaccine.id,
            'lot_id': lot.id,
            'quantity': 50.0,
            'uom_id': self.vaccine.uom_id.id,
            'source_location_id': self.cold_room_loc.id,
            'hold_location_id': self.hold_loc.id,
        })

        # Add readings for MKT calculation
        for temp in [9.0, 11.0, 14.0, 12.0]:
            self.env['pharma.temperature.reading'].create({
                'point_id': self.monitoring_point.id,
                'logger_id': self.logger_calibrated.id,
                'value': temp,
                'read_on': fields.Datetime.now(),
                'excursion_id': excursion.id,
            })

        lot._compute_cold_chain_metrics()
        self.assertEqual(lot.pharma_excursion_count, 1)
        self.assertGreater(lot.pharma_cumulative_excursion_minutes, 120)
        self.assertTrue(lot.pharma_budget_exceeded)
        self.assertGreater(lot.pharma_cold_mkt, 0.0)

    def test_08_device_reading_helper(self):
        """API helper for Device Capture / IoT ingest."""
        reading = self.env['pharma.temperature.reading'].create_device_reading(
            point_id=self.monitoring_point.id,
            value=4.5,
            logger_id=self.logger_calibrated.id,
            device_ref='IOT-PROBE-99'
        )
        self.assertEqual(reading.origin, 'device')
        self.assertEqual(reading.value, 4.5)
        self.assertEqual(reading.import_ref, 'IOT-PROBE-99')
        self.assertEqual(reading.status, 'in_range')

    def test_09_duplicate_file_upload_prevention(self):
        """Uploading the exact same logger file multiple times is prevented."""
        csv_content = b"Time,Temperature\n2026-11-24 10:00:00,4.5\n2026-11-24 10:15:00,4.8\n"
        import base64
        file_b64 = base64.b64encode(csv_content)

        wizard1 = self.env['pharma.cold.reading.import.wizard'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'file': file_b64.decode(),
            'filename': 'transit_logger_data.csv',
        })
        wizard1.action_import()

        # Attempting to import the exact same file again must raise UserError
        wizard2 = self.env['pharma.cold.reading.import.wizard'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'file': file_b64.decode(),
            'filename': 'transit_logger_data.csv',
        })
        with self.assertRaises(UserError):
            wizard2.action_import()

    def test_10_product_dock_tor(self):
        """Verify product dock TOR (Time Out of Refrigeration) configuration."""
        # Check product dock TOR (Time Out of Refrigeration)
        self.assertEqual(self.vaccine_tmpl.pharma_max_time_out_of_refrigeration, 30)

    def test_11_transit_mp_lifecycle_and_storage_cold_chain(self):
        """Auto-created transit MP naming, open/close lifecycle, locked point_type, and <15C cold chain threshold."""
        # 1. Storage category cold chain threshold (< 15°C)
        cat_unset = self.env['stock.storage.category'].create({'name': 'General Uncontrolled'})
        self.assertFalse(cat_unset.pharma_is_cold_chain)

        cat_crt = self.env['stock.storage.category'].create({
            'name': 'Controlled Room Temp (15-25C)',
            'pharma_temp_min': 15.0,
            'pharma_temp_max': 25.0,
        })
        self.assertFalse(cat_crt.pharma_is_cold_chain)

        cat_cool = self.env['stock.storage.category'].create({
            'name': 'Cool Storage (8-15C)',
            'pharma_temp_min': 8.0,
            'pharma_temp_max': 15.0,
        })
        self.assertTrue(cat_cool.pharma_is_cold_chain)

        # 2. Auto-created transit monitoring point naming, point_type lock, and open -> close lifecycle
        customer_loc = self.road_loc
        picking_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing')], limit=1)
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': customer_loc.id,
            'pharma_temp_logger_id': self.logger_calibrated.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 5,
                'location_id': self.stock_loc.id,
                'location_dest_id': customer_loc.id,
            })],
        })
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-TRANSIT-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        self.env['stock.quant']._update_available_quantity(self.vaccine, self.stock_loc, 5.0, lot_id=lot)
        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(picking.move_line_ids.lot_id, lot)
        picking.action_start_transit_logger()

        point = picking._get_or_create_transit_monitoring_point()
        self.assertTrue(point.name.startswith('MP - '))
        self.assertEqual(point.name, f"MP - {picking.name}")
        self.assertEqual(point.point_type, 'transit')
        self.assertEqual(point.picking_id, picking)
        self.assertEqual(point.transit_status, 'open')

        # Cannot change point_type away from transit
        with self.assertRaises(UserError):
            point.write({'point_type': 'cold_room'})

        # Add valid in-range reading and validate delivery
        self.env['pharma.temperature.reading'].create({
            'point_id': point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 5.0,
            'read_on': fields.Datetime.now(),
            'picking_id': picking.id,
        })
        picking.move_ids.quantity = 5
        with skip_transit_warning():
            picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(point.transit_status, 'close')

    def test_12_context_keys_cannot_bypass_cold_chain_checks(self):
        """Client-supplied context keys must not bypass cold-chain gates, storage class, or hold exclusion."""
        customer_loc = self.road_loc
        outgoing_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing')], limit=1)
        picking = self.env['stock.picking'].create({
            'picking_type_id': outgoing_type.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': customer_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 2,
                'location_id': self.stock_loc.id,
                'location_dest_id': customer_loc.id,
            })],
        })
        with self.assertRaises(UserError):
            picking.with_context(pharma_qa_disposition=True).button_validate()
        with self.assertRaises(UserError):
            picking.with_context(pharma_qa_disposition=True).action_put_in_pack()
        self.assertTrue(picking.move_ids.with_context(pharma_qa_disposition=True)._pharma_exclude_temp_hold())

        # Alert-level transit reading still triggers the warning wizard even with pharma_skip_transit_warning=True
        picking.pharma_temp_logger_id = self.logger_calibrated.id
        picking.action_start_transit_logger()
        point = picking._get_or_create_transit_monitoring_point()
        self.env['pharma.temperature.reading'].create({
            'point_id': point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 2.5,  # in alert band (2..3)
            'read_on': fields.Datetime.now(),
            'picking_id': picking.id,
        })
        action = picking.with_context(pharma_skip_transit_warning=True).button_validate()
        self.assertIsInstance(action, dict)
        self.assertEqual(action.get('res_model'), 'pharma.cold.transit.warning.wizard')

        # Storage class check cannot be bypassed via pharma_qa_disposition=True context key
        internal_type = self.env['stock.picking.type'].search([('code', '=', 'internal')], limit=1)
        internal_picking = self.env['stock.picking'].create({
            'picking_type_id': internal_type.id,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.rejected_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 1,
                'location_id': self.stock_loc.id,
                'location_dest_id': self.rejected_loc.id,
            })],
        })
        internal_picking.action_confirm()
        self.env['stock.move.line'].create({
            'move_id': internal_picking.move_ids.id,
            'picking_id': internal_picking.id,
            'product_id': self.vaccine.id,
            'product_uom_id': self.vaccine.uom_id.id,
            'quantity': 1.0,
            'location_id': self.stock_loc.id,
            'location_dest_id': self.rejected_loc.id,
        })
        with self.assertRaises(UserError):
            internal_picking.with_context(pharma_qa_disposition=True)._check_pharma_storage_class(internal_picking)

    def test_13_packed_and_owned_stock_excursion_hold_release_reject(self):
        """Hold, release, and reject moves preserve package_id and owner_id without negative quants."""
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-PKG-001',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()

        pack1 = self.env['stock.package'].create({'name': 'PACK-CC-01'})
        pack2 = self.env['stock.package'].create({'name': 'PACK-CC-02'})
        owner1 = self.env['res.partner'].create({'name': 'Consignment Owner A'})
        owner2 = self.env['res.partner'].create({'name': 'Consignment Owner B'})

        Quant = self.env['stock.quant']
        Quant._update_available_quantity(
            self.vaccine, self.cold_room_loc, 10.0, lot_id=lot, package_id=pack1, owner_id=owner1,
        )
        Quant._update_available_quantity(
            self.vaccine, self.cold_room_loc, 5.0, lot_id=lot, package_id=pack2, owner_id=owner2,
        )

        # Trigger excursion in Cold Room A
        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 13.0,
            'read_on': t0,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 13.5,
            'read_on': t0 + timedelta(minutes=25),
        })

        excursion = self.monitoring_point.open_excursion_id
        self.assertTrue(excursion)
        self.assertEqual(len(excursion.hold_line_ids), 2)

        # Source Cold Room A must have 0 and no negative quants anywhere
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot), 0.0)
        self.assertFalse(Quant.search([('product_id', '=', self.vaccine.id), ('quantity', '<', 0)]))

        # Hold location has both exact packed & owned quants
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.hold_loc, lot_id=lot, package_id=pack1, owner_id=owner1, strict=True,
            ),
            10.0,
        )
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.hold_loc, lot_id=lot, package_id=pack2, owner_id=owner2, strict=True,
            ),
            5.0,
        )

        # QA Release restores both packed & owned quants back to Cold Room A
        excursion.stability_note = "Stability confirmed for packed batches."
        excursion.with_user(self.qa_only).action_qa_release()
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot), 0.0)
        self.assertFalse(Quant.search([('product_id', '=', self.vaccine.id), ('quantity', '<', 0)]))
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.cold_room_loc, lot_id=lot, package_id=pack1, owner_id=owner1, strict=True,
            ),
            10.0,
        )
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.cold_room_loc, lot_id=lot, package_id=pack2, owner_id=owner2, strict=True,
            ),
            5.0,
        )

        # Second excursion -> QA Reject moves packed & owned stock to Rejected Location cleanly
        t1 = t0 + timedelta(hours=2)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 14.0,
            'read_on': t1,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 14.5,
            'read_on': t1 + timedelta(minutes=25),
        })
        excursion2 = self.monitoring_point.open_excursion_id
        self.assertTrue(excursion2)
        excursion2.stability_note = "Rejected due to repeated exposure."
        excursion2.with_user(self.qa_only).action_qa_reject()
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot), 0.0)
        self.assertFalse(Quant.search([('product_id', '=', self.vaccine.id), ('quantity', '<', 0)]))
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.rejected_loc, lot_id=lot, package_id=pack1, owner_id=owner1, strict=True,
            ),
            10.0,
        )
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.rejected_loc, lot_id=lot, package_id=pack2, owner_id=owner2, strict=True,
            ),
            5.0,
        )

    def test_14_zero_tolerance_and_spaced_short_excursion(self):
        """Tolerance 0 works immediately, and spaced readings exceeding tolerance still trigger excursion."""
        # 1. Tolerance = 0 must not fall back to 15 min
        zero_cat = self.env['stock.storage.category'].create({
            'name': 'Zero Tolerance Cold (2-8C)',
            'pharma_temp_min': 2.0,
            'pharma_temp_max': 8.0,
            'pharma_excursion_minutes': 0,
        })
        zero_prod_tmpl = self.env['product.template'].create({
            'name': 'Zero Tol Vaccine',
            'is_storable': True,
            'storage_category_id': zero_cat.id,
        })
        self.assertEqual(zero_prod_tmpl._pharma_temp_limits()['excursion_minutes'], 0)

        zero_loc = self.env['stock.location'].create({
            'name': 'Zero Tol Room',
            'location_id': self.stock_loc.id,
            'usage': 'internal',
            'storage_category_id': zero_cat.id,
        })
        zero_point = self.env['pharma.cold.monitoring.point'].create({
            'name': 'Zero Tol MP',
            'code': 'CMP-ZERO-01',
            'point_type': 'cold_room',
            'location_id': zero_loc.id,
            'logger_id': self.logger_calibrated.id,
        })
        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': zero_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 10.5,
            'read_on': t0,
        })
        self.assertTrue(zero_point.open_excursion_id)
        self.assertEqual(zero_point.open_excursion_id.minutes_allowed, 0)

        # 2. Spaced readings (30 min gap > 15 min tolerance): t=0 out of range, t=30 recovered
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-SPACED-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        self.env['stock.quant']._update_available_quantity(
            self.vaccine, self.cold_room_loc, 10.0, lot_id=lot,
        )
        t_start = t0 + timedelta(hours=1)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 12.0,
            'read_on': t_start,
        })
        self.assertFalse(self.monitoring_point.open_excursion_id)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 5.0,
            'read_on': t_start + timedelta(minutes=30),
        })
        excursion = self.monitoring_point.excursion_ids.filtered(
            lambda e: e.started_on == t_start
        )
        self.assertTrue(excursion)
        self.assertEqual(excursion.ended_on, t_start + timedelta(minutes=30))
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot),
            10.0,
        )

    def test_15_earlier_peak_requarantine_and_room_temp_hold(self):
        """Earlier out-of-range peak is included, worsening peak re-quarantines, and 15-25C products are held."""
        crt_cat = self.env['stock.storage.category'].create({
            'name': 'CRT Storage (15-25C)',
            'pharma_temp_min': 15.0,
            'pharma_temp_max': 25.0,
            'pharma_excursion_minutes': 15,
        })
        crt_tmpl = self.env['product.template'].create({
            'name': 'Amoxicillin 500mg CRT',
            'is_storable': True,
            'storage_category_id': crt_cat.id,
        })
        crt_prod = crt_tmpl.product_variant_id
        crt_lot = self.env['stock.lot'].create({
            'name': 'BATCH-CRT-01',
            'product_id': crt_prod.id,
            'company_id': self.env.company.id,
        })
        crt_lot.action_approve_lot()

        crt_loc = self.env['stock.location'].create({
            'name': 'CRT Warehouse Zone',
            'location_id': self.stock_loc.id,
            'usage': 'internal',
            'storage_category_id': crt_cat.id,
        })
        crt_mp = self.env['pharma.cold.monitoring.point'].create({
            'name': 'CRT MP',
            'code': 'CMP-CRT-01',
            'point_type': 'warehouse',
            'location_id': crt_loc.id,
            'logger_id': self.logger_calibrated.id,
        })
        self.env['stock.quant']._update_available_quantity(
            crt_prod, crt_loc, 20.0, lot_id=crt_lot,
        )
        # Also place a wider-range product (10-30C) in the same CRT zone to verify re-quarantine on worsening peak
        wide_tmpl = self.env['product.template'].create({
            'name': 'Wide Range Syrup',
            'is_storable': True,
            'pharma_temp_min': 10.0,
            'pharma_temp_max': 30.0,
        })
        wide_prod = wide_tmpl.product_variant_id
        wide_lot = self.env['stock.lot'].create({
            'name': 'BATCH-WIDE-01',
            'product_id': wide_prod.id,
            'company_id': self.env.company.id,
        })
        wide_lot.action_approve_lot()
        self.env['stock.quant']._update_available_quantity(
            wide_prod, crt_loc, 15.0, lot_id=wide_lot,
        )

        # Reading 1 at t=0: 29.0C (breaches 15-25C, NOT 10-30C)
        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': crt_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': 29.0,
            'read_on': t0,
        })
        # Reading 2 at t=35 (> 30 min default): 26.0C (lower than earlier 29.0C)
        self.env['pharma.temperature.reading'].create({
            'point_id': crt_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': 26.0,
            'read_on': t0 + timedelta(minutes=35),
        })
        exc = crt_mp.open_excursion_id
        self.assertTrue(exc)
        # Must include earlier 29.0C reading
        self.assertEqual(exc.max_temp, 29.0)
        # CRT product (15-25C) is held; wide-range (10-30C) is not yet breached
        self.assertEqual(self.env['stock.quant']._get_available_quantity(crt_prod, self.hold_loc, lot_id=crt_lot), 20.0)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(wide_prod, crt_loc, lot_id=wide_lot), 15.0)

        # Reading 3 worsens to 32.0C -> re-checks and quarantines the 10-30C product too
        self.env['pharma.temperature.reading'].create({
            'point_id': crt_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': 32.0,
            'read_on': t0 + timedelta(minutes=40),
        })
        self.assertEqual(exc.max_temp, 32.0)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(wide_prod, self.hold_loc, lot_id=wide_lot), 15.0)

    def test_16_import_timezone_fahrenheit_and_strict_format(self):
        """Logger import converts local TZ -> UTC, °F -> °C, and refuses ambiguous fallback formats."""
        import base64
        logger_f = self.env['maintenance.equipment'].create({
            'name': 'US Fahrenheit Logger',
            'equipment_class': 'testing',
            'calibration_required': True,
            'pharma_logger_type': 'data_logger',
            'pharma_logger_date_format': '%d/%m/%Y %H:%M:%S',
            'pharma_logger_tz': 'Asia/Kolkata',
            'pharma_logger_temp_unit': 'f',
        })
        logger_f.write({'next_calibration_date': (datetime.now() + timedelta(days=90)).date()})
        csv_ok = b"Time,Temperature\n01/02/2026 10:30:00,41.0\n01/02/2026 10:45:00,41.0\n"
        wiz = self.env['pharma.cold.reading.import.wizard'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': logger_f.id,
            'file': base64.b64encode(csv_ok).decode(),
            'filename': 'f_ist.csv',
        })
        wiz.action_import()
        imported = self.env['pharma.temperature.reading'].search([
            ('import_ref', '=', 'f_ist.csv'),
        ], order='read_on asc')
        self.assertEqual(len(imported), 2)
        # 2026-02-01 10:30:00 IST (+05:30) == 2026-02-01 05:00:00 UTC; 41°F == 5°C
        self.assertEqual(imported[0].read_on, datetime(2026, 2, 1, 5, 0, 0))
        self.assertAlmostEqual(imported[0].value, 5.0, places=2)

        # Wrong format must fail strictly instead of guessing fallback formats
        csv_bad = b"Time,Temperature\n2026-02-01 11:00:00,41.0\n"
        wiz_bad = self.env['pharma.cold.reading.import.wizard'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': logger_f.id,
            'file': base64.b64encode(csv_bad).decode(),
            'filename': 'bad_fmt.csv',
        })
        with self.assertRaises(UserError):
            wiz_bad.action_import()

    def test_18_hold_stock_excluded_from_internal_and_scrap_moves(self):
        """Held stock is excluded from internal transfers, MOs, and scrap reservations/executions."""
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-HOLD-EXCL-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.vaccine, self.hold_loc, 10.0, lot_id=lot)

        internal_type = self.env['stock.picking.type'].search([('code', '=', 'internal')], limit=1)
        internal_picking = self.env['stock.picking'].create({
            'picking_type_id': internal_type.id,
            'location_id': self.hold_loc.location_id.id,
            'location_dest_id': self.stock_loc.id,
            'move_ids': [(0, 0, {
                'product_id': self.vaccine.id,
                'product_uom_qty': 5,
                'location_id': self.hold_loc.location_id.id,
                'location_dest_id': self.stock_loc.id,
            })],
        })
        internal_picking.action_confirm()
        internal_picking.action_assign()
        # Hold location must not be reserved even on internal moves
        self.assertEqual(internal_picking.move_ids.quantity, 0.0)

        # Direct move from hold_loc without qa_disposition() must fail
        scrap_loc = self.env['stock.location'].search([('usage', '=', 'inventory')], limit=1)
        scrap_move = self.env['stock.move'].create({
            'product_id': self.vaccine.id,
            'product_uom_qty': 2,
            'product_uom': self.vaccine.uom_id.id,
            'location_id': self.hold_loc.id,
            'location_dest_id': scrap_loc.id,
        })
        scrap_move._action_confirm()
        self.env['stock.move.line'].create({
            'move_id': scrap_move.id,
            'product_id': self.vaccine.id,
            'product_uom_id': self.vaccine.uom_id.id,
            'lot_id': lot.id,
            'quantity': 2.0,
            'picked': True,
            'location_id': self.hold_loc.id,
            'location_dest_id': scrap_loc.id,
        })
        scrap_move.picked = True
        with self.assertRaises(UserError):
            scrap_move._action_done()

    def test_19_access_rights_partial_release_zero_celsius_and_multicompany(self):
        """Verify ACLs (User vs QA), per-line partial release/reject, 0.0C tracking, and company isolation."""
        import base64
        # 1. Exact 0.0C min/max tracking on a freezer monitoring point
        freezer_cat = self.env['stock.storage.category'].create({
            'name': 'Freezer (-25 to -15C)',
            'pharma_temp_min': -25.0,
            'pharma_temp_max': -15.0,
            'pharma_excursion_minutes': 10,
        })
        freezer_loc = self.env['stock.location'].create({
            'name': 'Freezer Room 01',
            'location_id': self.stock_loc.id,
            'usage': 'internal',
            'storage_category_id': freezer_cat.id,
        })
        freezer_mp = self.env['pharma.cold.monitoring.point'].create({
            'name': 'Freezer MP',
            'code': 'CMP-FRZ-01',
            'point_type': 'freezer',
            'location_id': freezer_loc.id,
            'logger_id': self.logger_calibrated.id,
        })
        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': freezer_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': 0.0,
            'read_on': t0,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': freezer_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': 0.0,
            'read_on': t0 + timedelta(minutes=15),
        })
        frz_exc = freezer_mp.open_excursion_id
        self.assertTrue(frz_exc)
        self.env['pharma.temperature.reading'].create({
            'point_id': freezer_mp.id,
            'logger_id': self.logger_calibrated.id,
            'value': -2.0,
            'read_on': t0 + timedelta(minutes=20),
        })
        # max_temp must stay 0.0, not be overwritten by -2.0
        self.assertEqual(frz_exc.max_temp, 0.0)
        self.assertEqual(frz_exc.min_temp, -2.0)

        # 2. Normal user cannot modify excursion state or create/write hold lines
        with self.assertRaises(AccessError):
            frz_exc.with_user(self.operator).write({'state': 'released'})
        with self.assertRaises(AccessError):
            self.env['pharma.cold.hold.line'].with_user(self.operator).create({
                'excursion_id': frz_exc.id,
                'product_id': self.vaccine.id,
                'lot_id': self.env['stock.lot'].create({
                    'name': 'LOT-ACL-01',
                    'product_id': self.vaccine.id,
                    'company_id': self.env.company.id,
                }).id,
                'quantity': 1.0,
                'source_location_id': self.cold_room_loc.id,
                'hold_location_id': self.hold_loc.id,
            })

        # 3. QA user CAN import readings via wizard
        csv_qa = b"Time,Temperature\n2026-11-25 10:00:00,4.5\n"
        wiz_qa = self.env['pharma.cold.reading.import.wizard'].with_user(self.qa_only).create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'file': base64.b64encode(csv_qa).decode(),
            'filename': 'qa_import.csv',
        })
        wiz_qa.action_import()
        self.assertTrue(self.env['pharma.temperature.reading'].search([('import_ref', '=', 'qa_import.csv')]))

        # 4. Partial release & partial reject per hold line
        lot_a = self.env['stock.lot'].create({
            'name': 'BATCH-PART-A',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot_b = self.env['stock.lot'].create({
            'name': 'BATCH-PART-B',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot_a.action_approve_lot()
        lot_b.action_approve_lot()
        self.env['stock.quant']._update_available_quantity(self.vaccine, self.cold_room_loc, 10.0, lot_id=lot_a)
        self.env['stock.quant']._update_available_quantity(self.vaccine, self.cold_room_loc, 8.0, lot_id=lot_b)

        t_exc = t0 + timedelta(hours=3)
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 13.0,
            'read_on': t_exc,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 13.5,
            'read_on': t_exc + timedelta(minutes=25),
        })
        part_exc = self.monitoring_point.open_excursion_id
        part_exc.stability_note = "Batch A stable; Batch B rejected."
        line_a = part_exc.hold_line_ids.filtered(lambda line: line.lot_id == lot_a)
        line_b = part_exc.hold_line_ids.filtered(lambda line: line.lot_id == lot_b)

        line_a.with_user(self.qa_only).action_qa_release()
        self.assertEqual(line_a.state, 'released')
        self.assertEqual(part_exc.state, 'under_investigation')

        line_b.with_user(self.qa_only).action_qa_reject()
        self.assertEqual(line_b.state, 'rejected')
        self.assertEqual(part_exc.state, 'partially_released')
        self.assertEqual(part_exc.disposition, 'partial')
        self.assertEqual(self.env['stock.quant']._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot_a), 10.0)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(self.vaccine, self.rejected_loc, lot_id=lot_b), 8.0)

        # 5. Multi-company isolation on monitoring points & excursions
        company_b = self.env['res.company'].create({'name': 'Pharma Subsidiary B'})
        mp_b = self.env['pharma.cold.monitoring.point'].sudo().create({
            'name': 'Company B Cold Room',
            'code': 'CMP-COMP-B',
            'point_type': 'cold_room',
            'company_id': company_b.id,
        })
        self.assertFalse(
            self.env['pharma.cold.monitoring.point'].with_user(self.operator).search([('id', '=', mp_b.id)])
        )

    def test_20_worsening_peak_reholds_previously_released_stock(self):
        """If QA releases an ongoing excursion and the peak worsens, released stock is re-held."""
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-REHOLD-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.vaccine, self.cold_room_loc, 10.0, lot_id=lot)

        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 11.0,
            'read_on': t0,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 12.0,
            'read_on': t0 + timedelta(minutes=20),
        })
        exc = self.monitoring_point.open_excursion_id
        self.assertTrue(exc)
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot), 10.0)

        # QA releases while excursion is still open
        exc.stability_note = "12C for 20 min acceptable."
        exc.with_user(self.qa_only).action_qa_release()
        self.assertEqual(exc.state, 'released')
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot), 10.0)

        # Peak worsens to 18.0C -> must re-hold the released stock and re-open excursion
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 18.0,
            'read_on': t0 + timedelta(minutes=25),
        })
        self.assertEqual(exc.max_temp, 18.0)
        self.assertEqual(exc.state, 'under_investigation')
        self.assertFalse(exc.disposition)
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.cold_room_loc, lot_id=lot), 0.0)
        self.assertEqual(Quant._get_available_quantity(self.vaccine, self.hold_loc, lot_id=lot), 10.0)

    def test_21_rejected_excursion_destruction_wizard(self):
        """QA can destroy rejected excursion stock from Rejected Location to Inventory Adjustment."""
        import base64
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-DESTROY-01',
            'product_id': self.vaccine.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        pack = self.env['stock.package'].create({'name': 'PACK-DEST-01'})
        owner = self.env['res.partner'].create({'name': 'Destroy Owner'})
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(
            self.vaccine, self.cold_room_loc, 10.0, lot_id=lot, package_id=pack, owner_id=owner,
        )

        t0 = datetime.now()
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 15.0,
            'read_on': t0,
        })
        self.env['pharma.temperature.reading'].create({
            'point_id': self.monitoring_point.id,
            'logger_id': self.logger_calibrated.id,
            'value': 16.0,
            'read_on': t0 + timedelta(minutes=20),
        })
        exc = self.monitoring_point.open_excursion_id
        self.assertTrue(exc)

        # Cannot destroy before rejection
        with self.assertRaises(UserError):
            exc.with_user(self.qa_stock).action_open_destruction_wizard()

        exc.stability_note = "Rejected due to excursion."
        exc.with_user(self.qa_only).action_qa_reject()
        self.assertTrue(exc.has_rejected_stock)
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.rejected_loc, lot_id=lot, package_id=pack, owner_id=owner, strict=True,
            ),
            10.0,
        )

        # Normal user cannot open destruction wizard
        with self.assertRaises(AccessError):
            exc.with_user(self.operator).action_open_destruction_wizard()

        action = exc.with_user(self.qa_stock).action_open_destruction_wizard()
        self.assertEqual(action['res_model'], 'pharma.cold.destruction.wizard')
        wizard = self.env['pharma.cold.destruction.wizard'].with_user(self.qa_stock).browse(action['res_id'])
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.available_qty, 10.0)

        wizard.write({
            'destruction_date': fields.Date.today(),
            'destruction_method': 'incineration',
            'witness_id': self.qa_only.id,
            'certificate': base64.b64encode(b'CERT-PDF').decode(),
            'certificate_filename': 'destruction_cert.pdf',
        })
        wizard.action_confirm_destruction()

        self.assertTrue(exc.destroyed)
        self.assertEqual(exc.destruction_picking_count, 1)
        self.assertEqual(
            Quant._get_available_quantity(
                self.vaccine, self.rejected_loc, lot_id=lot, package_id=pack, owner_id=owner, strict=True,
            ),
            0.0,
        )
        self.assertFalse(Quant.search([('product_id', '=', self.vaccine.id), ('quantity', '<', 0)]))
        with self.assertRaises(UserError):
            exc.with_user(self.qa_stock).action_open_destruction_wizard()
