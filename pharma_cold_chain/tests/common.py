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

from odoo.addons.pharmaceutical_base.tests.common import PharmaTestCommon


class PharmaColdChainCommon(PharmaTestCommon):
    """Setup helpers for cold chain monitoring points, storage limits, and loggers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # QA is a review role and does not inherit the User role's create rights.
        cls.qa_only = cls.env['res.users'].create({
            'name': 'Cold Chain QA Reviewer', 'login': 'pharma_cold_test_qa_only',
            'group_ids': [(4, cls.env.ref('pharmaceutical_base.group_pharma_role_qa').id)],
        })
        # QA reviewer who also has Inventory access (reads disposition transfers).
        cls.qa_stock = cls.env['res.users'].create({
            'name': 'Cold Chain QA Inventory', 'login': 'pharma_cold_test_qa_stock',
            'group_ids': [(4, cls.env.ref('pharmaceutical_base.group_pharma_role_qa').id),
                          (4, cls.env.ref('stock.group_stock_user').id)],
        })

        # Configure company rejected location and temp hold location
        cls.stock_loc = cls.env.ref('stock.stock_location_stock')
        # QA hold / release / reject transfers use the internal operation type,
        # which stays archived until multi-step locations are enabled.
        cls.env.ref('stock.picking_type_internal').active = True
        # Outgoing cold chain transfers in these tests leave to a transit
        # location (not a customer), so no dispatch shipment is required.
        cls.road_loc = cls.env['stock.location'].create({
            'name': 'Refrigerated Road Transit',
            'usage': 'transit',
        })
        cls.hold_loc = cls.env['stock.location'].create({
            'name': 'Cold Chain Temperature Hold',
            'location_id': cls.stock_loc.location_id.id,
            'usage': 'internal',
            'pharma_is_temperature_hold': True,
        })
        cls.rejected_loc = cls.env['stock.location'].create({
            'name': 'GMP Rejected Storage',
            'location_id': cls.stock_loc.location_id.id,
            'usage': 'internal',
        })
        cls.env.company.write({
            'pharma_temperature_hold_location_id': cls.hold_loc.id,
            'pharma_rejected_location_id': cls.rejected_loc.id,
        })

        # Storage Class (2°C to 8°C, Alert 3°C to 7°C, 15 min tolerance)
        cls.cold_storage_cat = cls.env['stock.storage.category'].create({
            'name': 'Cold Chain (2-8°C)',
            'pharma_temp_min': 2.0,
            'pharma_temp_max': 8.0,
            'pharma_alert_min': 3.0,
            'pharma_alert_max': 7.0,
            'pharma_excursion_minutes': 15,
            'pharma_hold_location_id': cls.hold_loc.id,
        })

        # Monitored Location
        cls.cold_room_loc = cls.env['stock.location'].create({
            'name': 'Cold Room A',
            'location_id': cls.stock_loc.id,
            'usage': 'internal',
            'storage_category_id': cls.cold_storage_cat.id,
        })

        # Equipment: Cold Room Chamber & Temp Logger
        cls.cold_chamber = cls.env['maintenance.equipment'].create({
            'name': 'Cold Storage Chamber 01',
            'equipment_class': 'utility',
        })
        cls.logger_calibrated = cls.env['maintenance.equipment'].create({
            'name': 'Calibrated Temp Probe P-01',
            'equipment_class': 'testing',
            'calibration_required': True,
            'pharma_logger_type': 'fixed_sensor',
        })
        # Set calibration_state = 'ok'
        future_cal_date = (datetime.now() + timedelta(days=90)).date()
        cls.logger_calibrated.write({
            'next_calibration_date': future_cal_date,
        })

        # Logger overdue
        cls.logger_overdue = cls.env['maintenance.equipment'].create({
            'name': 'Expired Temp Probe P-02',
            'equipment_class': 'testing',
            'calibration_required': True,
            'pharma_logger_type': 'data_logger',
        })
        cls.logger_overdue.write({
            'next_calibration_date': (datetime.now() - timedelta(days=10)).date(),
        })

        # Monitoring Point
        cls.monitoring_point = cls.env['pharma.cold.monitoring.point'].create({
            'name': 'Cold Room A - Vaccine Store',
            'code': 'CMP-TEST-001',
            'point_type': 'cold_room',
            'location_id': cls.cold_room_loc.id,
            'logger_id': cls.logger_calibrated.id,
            'reading_mode': 'sensor',
            'expected_interval_min': 15,
        })

        # Cold chain vaccine product
        cls.vaccine_tmpl = cls.env['product.template'].create({
            'name': 'Rabies Vaccine 2.5 IU',
            'is_storable': True,
            'tracking': 'lot',
            'storage_category_id': cls.cold_storage_cat.id,
        })
        cls.vaccine = cls.vaccine_tmpl.product_variant_id

        # Non-cold chain product
        cls.paracetamol_tmpl = cls.env['product.template'].create({
            'name': 'Paracetamol 500mg',
            'is_storable': True,
        })
        cls.paracetamol = cls.paracetamol_tmpl.product_variant_id

    def _reading(self, value, when=None, point=None, **vals):
        """Record a temperature reading (on the Cold Room A point by default)."""
        vals = dict({
            'logger_id': self.logger_calibrated.id,
            'value': value,
            'read_on': when or datetime.now(),
        }, **vals)
        if point is not False:
            vals['point_id'] = (point or self.monitoring_point).id
        return self.env['pharma.temperature.reading'].create(vals)

    def _approved_lot(self, name, location=None, qty=0.0, product=None, **quant_vals):
        """Create an approved lot and optionally place ``qty`` units of it in ``location``."""
        product = product or self.vaccine
        lot = self.env['stock.lot'].create({
            'name': name,
            'product_id': product.id,
            'company_id': self.env.company.id,
        })
        lot.action_approve_lot()
        if location and qty:
            self.env['stock.quant']._update_available_quantity(
                product, location, qty, lot_id=lot, **quant_vals)
        return lot

    def _cold_delivery(self, qty, logger=True, product=None, source=None):
        """A confirmed and reserved outgoing cold chain transfer to the road transit location."""
        product = product or self.vaccine
        source = source or self.stock_loc
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.env.ref('stock.picking_type_out').id,
            'location_id': source.id,
            'location_dest_id': self.road_loc.id,
            'pharma_temp_logger_id': self.logger_calibrated.id if logger else False,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'location_id': source.id,
                'location_dest_id': self.road_loc.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking
