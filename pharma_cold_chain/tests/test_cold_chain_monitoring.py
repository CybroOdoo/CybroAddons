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
from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaColdChainCommon


@tagged('post_install', '-at_install')
class TestColdChainMonitoring(PharmaColdChainCommon):
    """Configuration constraints, readings and monitoring point behaviour."""

    def test_01_storage_class_limit_constraints(self):
        """Storage class rejects inverted ranges, alert bands outside limits and negative tolerance."""
        Category = self.env['stock.storage.category']
        self.assertEqual(self.cold_storage_cat.storage_condition_display, 'Store 2–8°C')
        self.assertTrue(self.cold_storage_cat.pharma_is_cold_chain)
        bad_values = [
            {'pharma_temp_min': 8.0, 'pharma_temp_max': 2.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_alert_min': 1.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_alert_max': 9.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0,
             'pharma_alert_min': 7.0, 'pharma_alert_max': 3.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_excursion_minutes': -1},
        ]
        for vals in bad_values:
            with self.assertRaises(ValidationError):
                Category.create(dict(vals, name='Invalid Class'))
        # Choosing a hold area on the class flags that location as Temperature Hold.
        area = self.env['stock.location'].create({
            'name': 'Class Hold Area', 'location_id': self.stock_loc.id, 'usage': 'internal',
        })
        self.assertFalse(area.pharma_is_temperature_hold)
        self.cold_storage_cat.write({'pharma_hold_location_id': area.id})
        self.assertTrue(area.pharma_is_temperature_hold)

    def test_02_product_limit_constraints_and_defaults(self):
        """Product limits validate alert band and tolerance; products without limits are not cold chain."""
        Template = self.env['product.template']
        bad_values = [
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_alert_min': 1.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_alert_max': 9.0},
            {'pharma_temp_min': 2.0, 'pharma_temp_max': 8.0, 'pharma_excursion_minutes': -5},
        ]
        for vals in bad_values:
            with self.assertRaises(ValidationError):
                Template.create(dict(vals, name='Invalid Insulin'))
        limits = self.paracetamol._pharma_temp_limits()
        self.assertFalse(limits['has_temp_limits'])
        self.assertFalse(limits['is_cold_chain'])
        self.assertEqual(limits['excursion_budget_minutes'], 120)
        self.assertFalse(self.paracetamol_tmpl.pharma_cold_chain)
        self.assertTrue(self.vaccine_tmpl.pharma_cold_chain)

    def test_03_company_hold_location_settings(self):
        """Company hold location must be internal and is flagged as Temperature Hold when chosen."""
        with self.assertRaises(ValidationError):
            self.env.company.pharma_temperature_hold_location_id = self.road_loc
        area = self.env['stock.location'].create({
            'name': 'Company Hold Area', 'location_id': self.stock_loc.id, 'usage': 'internal',
        })
        settings = self.env['res.config.settings'].create({
            'pharma_temperature_hold_location_id': area.id,
        })
        settings.execute()
        self.assertEqual(self.env.company.pharma_temperature_hold_location_id, area)
        self.assertTrue(area.pharma_is_temperature_hold)

    def test_04_logger_due_soon_flags_reading(self):
        """A logger due for calibration today still records but flags the reading with a warning."""
        logger = self.env['maintenance.equipment'].create({
            'name': 'Probe Due Today',
            'equipment_class': 'testing',
            'calibration_required': True,
            'pharma_logger_type': 'wireless_ble',
        })
        logger.write({'next_calibration_date': fields.Date.context_today(logger)})
        self.assertTrue(logger.pharma_is_temp_logger)
        self.assertEqual(logger.calibration_state, 'due_soon')
        self.assertEqual(logger._pharma_check_logger_calibration(), 'due_soon')
        reading = self._reading(5.0, logger_id=logger.id)
        self.assertTrue(reading.calibration_warning)
        self.assertEqual(reading.logger_calibration_state, 'due_soon')
        self.assertEqual(reading.limit_min, 2.0)
        self.assertEqual(reading.limit_max, 8.0)

    def test_05_reading_creation_guards(self):
        """Readings need a point, cannot target closed transit points or storage points for a transfer."""
        Reading = self.env['pharma.temperature.reading']
        with self.assertRaises(UserError):
            Reading.create({'value': 4.0, 'logger_id': self.logger_calibrated.id})
        # The point may come from the context default.
        reading = Reading.with_context(default_point_id=self.monitoring_point.id).create({
            'value': 4.0, 'logger_id': self.logger_calibrated.id,
        })
        self.assertEqual(reading.point_id, self.monitoring_point)
        closed_point = self.env['pharma.cold.monitoring.point'].create({
            'name': 'Closed Van', 'code': 'VAN-CLOSED', 'point_type': 'transit',
            'transit_status': 'close', 'logger_id': self.logger_calibrated.id,
        })
        with self.assertRaises(UserError):
            self._reading(5.0, point=closed_point)
        picking = self._cold_delivery(1)
        with self.assertRaises(UserError):
            self._reading(5.0, picking_id=picking.id)
        # Without a point, a transfer reading creates the transfer's transit point.
        transit_reading = self._reading(5.0, point=False, picking_id=picking.id)
        self.assertEqual(transit_reading.point_id.code, f"TRN-{picking.id}")
        self.assertEqual(transit_reading.point_id.point_type, 'transit')
        picking.action_cancel()
        with self.assertRaises(UserError):
            self._reading(5.0, point=False, picking_id=picking.id)

    def test_06_reading_form_defaults_and_display(self):
        """Reading defaults and onchange preview the point limits and logger calibration."""
        Reading = self.env['pharma.temperature.reading']
        defaults = Reading.with_context(default_point_id=self.monitoring_point.id).default_get([
            'point_id', 'limit_min', 'limit_max', 'alert_min', 'alert_max',
            'logger_id', 'logger_calibration_state',
        ])
        self.assertEqual(defaults['limit_min'], 2.0)
        self.assertEqual(defaults['limit_max'], 8.0)
        self.assertEqual(defaults['alert_min'], 3.0)
        self.assertEqual(defaults['alert_max'], 7.0)
        self.assertEqual(defaults['logger_id'], self.logger_calibrated.id)
        self.assertEqual(defaults['logger_calibration_state'], 'ok')

        draft = Reading.new({'point_id': self.monitoring_point.id})
        draft._onchange_point_or_logger()
        self.assertEqual(draft.logger_id, self.logger_calibrated)
        self.assertEqual(draft.limit_max, 8.0)
        self.assertEqual(draft.logger_calibration_state, 'ok')

        picking = self._cold_delivery(1)
        from_picking = Reading.new({'picking_id': picking.id})
        from_picking._onchange_point_or_logger()
        self.assertEqual(from_picking.logger_id, self.logger_calibrated)

        empty = Reading.new({})
        empty._onchange_point_or_logger()
        self.assertFalse(empty.logger_calibration_state)

        reading = self._reading(4.5)
        self.assertIn('4.5°C', reading.display_name)

    def test_07_point_fallback_limits_and_actions(self):
        """Points without a storage class use facility defaults; actions filter on the point."""
        Point = self.env['pharma.cold.monitoring.point']
        freezer = Point.create({'name': 'Bare Freezer', 'code': 'FRZ-BARE', 'point_type': 'freezer'})
        limits = freezer._get_effective_limits()
        self.assertEqual((limits['temp_min'], limits['temp_max']), (-25.0, -15.0))
        crt = Point.create({'name': 'Bare CRT', 'code': 'CRT-BARE', 'point_type': 'warehouse'})
        self.assertEqual(crt._get_effective_limits()['excursion_minutes'], 30)

        self._reading(5.0)
        self.assertEqual(self.monitoring_point.reading_count, 1)
        self.assertEqual(self.monitoring_point.excursion_count, 0)
        action = self.monitoring_point.action_view_readings()
        self.assertEqual(action['domain'], [('point_id', '=', self.monitoring_point.id)])
        self.assertEqual(action['context'], {'default_point_id': self.monitoring_point.id})
        action = self.monitoring_point.action_view_excursions()
        self.assertEqual(action['domain'], [('point_id', '=', self.monitoring_point.id)])

        picking = self._cold_delivery(1)
        transit = Point.create({
            'name': 'Van For Picking', 'code': 'VAN-PICK', 'point_type': 'transit',
            'picking_id': picking.id, 'transit_status': 'close',
        })
        self.assertEqual(transit.storage_category_id, self.cold_storage_cat)
        action = transit.action_view_readings()
        self.assertFalse(action['context']['create'])
        # A non transit point can change its facility type.
        crt.write({'point_type': 'cold_room'})
        self.assertEqual(crt.point_type, 'cold_room')

    def test_08_alert_bound_helper(self):
        """Alert bounds are only active inside the permitted range; 0.0 only when range spans zero."""
        check = self.env['pharma.cold.monitoring.point']._is_alert_bound_active
        self.assertFalse(check(False, 2.0, 8.0))
        self.assertTrue(check(0.0, -5.0, 5.0))
        self.assertFalse(check(0.0, 2.0, 8.0))
        self.assertFalse(check(1.0, 2.0, 8.0))
        self.assertFalse(check(9.0, 2.0, 8.0))
        self.assertTrue(check(3.0, 2.0, 8.0))

    def test_09_low_side_alert_excursion_and_recovery(self):
        """Low alert warns, cold excursion opens below minimum and closes on recovery."""
        t0 = datetime.now() - timedelta(hours=1)
        alert = self._reading(2.5, t0)
        self.assertEqual(alert.status, 'alert')
        self.assertEqual(self.monitoring_point.state, 'warning')
        self._reading(5.0, t0 + timedelta(minutes=5))
        self.assertEqual(self.monitoring_point.state, 'ok')

        self._reading(1.0, t0 + timedelta(minutes=10))
        self._reading(0.5, t0 + timedelta(minutes=30))
        excursion = self.monitoring_point.open_excursion_id
        self.assertTrue(excursion)
        self.assertEqual(excursion.min_temp, 0.5)
        self.assertEqual(excursion.max_temp, 1.0)
        self.assertEqual(excursion.scope, 'storage')

        self._reading(5.0, t0 + timedelta(minutes=40))
        self.assertFalse(self.monitoring_point.open_excursion_id)
        self.assertFalse(self.monitoring_point.out_since)
        self.assertEqual(self.monitoring_point.state, 'ok')
        self.assertEqual(excursion.ended_on, t0 + timedelta(minutes=40))
        self.assertAlmostEqual(excursion.duration_minutes, 30.0, places=1)
        self.assertEqual(self.monitoring_point.excursion_count, 1)

    def test_10_offline_and_missed_upload_crons(self):
        """Crons flag silent sensors and missing logger uploads with one To-Do per issue."""
        Point = self.env['pharma.cold.monitoring.point']
        old = datetime.now() - timedelta(days=2)
        self._reading(5.0, old)
        self.assertEqual(self.monitoring_point.last_reading_on, old)
        manual = Point.create({
            'name': 'Pharmacy Fridge', 'code': 'FRG-MAN', 'point_type': 'fridge',
            'reading_mode': 'manual', 'manual_per_day': 2,
        })
        no_owner = Point.create({
            'name': 'Unowned Fridge', 'code': 'FRG-NONE', 'point_type': 'fridge',
            'responsible_id': False, 'last_reading_on': old,
        })
        self.env.cr.execute(
            "UPDATE pharma_cold_monitoring_point SET create_date = %s WHERE id = %s",
            (old, manual.id),
        )
        manual.invalidate_recordset(['create_date'])

        Point._cron_check_offline_points()
        Point._cron_check_offline_points()
        self.assertEqual(self.monitoring_point.state, 'offline')
        self.assertEqual(len(self.monitoring_point.activity_ids), 1)
        self.assertIn('Offline', self.monitoring_point.activity_ids.summary)
        self.assertEqual(manual.state, 'offline')
        self.assertEqual(len(manual.activity_ids), 1)
        self.assertIn('Missing Logger Upload', manual.activity_ids.summary)
        self.assertEqual(no_owner.state, 'offline')
        self.assertFalse(no_owner.activity_ids)

        # A fresh in-range reading brings the offline point back to normal.
        self._reading(5.0)
        self.assertEqual(self.monitoring_point.state, 'ok')

    def test_11_lot_cold_chain_history_actions(self):
        """Lot MKT helper handles edge cases and lot actions open its excursions and report."""
        Lot = self.env['stock.lot']
        self.assertEqual(Lot._calculate_haynes_mkt([]), 0.0)
        self.assertEqual(Lot._calculate_haynes_mkt([-300.0]), 0.0)
        self.assertAlmostEqual(Lot._calculate_haynes_mkt([5.0, 5.0]), 5.0, places=1)
        lot = self._approved_lot('LOT-HISTORY', self.cold_room_loc, 4.0)
        t0 = datetime.now() - timedelta(hours=1)
        self._reading(12.0, t0)
        self._reading(12.0, t0 + timedelta(minutes=20))
        excursion = self.monitoring_point.open_excursion_id
        self.assertEqual(lot.pharma_excursion_count, 1)
        action = lot.action_view_cold_excursions()
        self.assertEqual(action['domain'], [('id', 'in', excursion.ids)])
        self.assertEqual(action['context'], {'default_lot_id': lot.id})
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        report = lot.action_print_batch_cold_chain_report()
        self.assertEqual(report['type'], 'ir.actions.report')
        self.assertEqual(report['context']['active_ids'], lot.ids)
