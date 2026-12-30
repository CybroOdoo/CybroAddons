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
from odoo import api, fields, models
from odoo.exceptions import UserError


class PharmaTemperatureReading(models.Model):
    """Immutable temperature measurement recorded for cold chain monitoring."""
    _name = 'pharma.temperature.reading'
    _description = 'Cold Chain Temperature Reading'
    _order = 'read_on desc, id desc'

    def _compute_display_name(self):
        for rec in self:
            val_str = f"{rec.value:.1f}°C" if rec.value is not False else ''
            if rec.read_on:
                local_dt = fields.Datetime.context_timestamp(rec, rec.read_on)
                time_str = local_dt.strftime('%H:%M')
            else:
                time_str = ''
            rec.display_name = f"{val_str} ({time_str})" if val_str and time_str else (val_str or f"Reading #{rec.id}")

    point_id = fields.Many2one(
        comodel_name='pharma.cold.monitoring.point',
        string='Monitoring Point',
        required=False,
        index=True,
        ondelete='restrict',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        related='point_id.company_id',
        store=True,
        index=True,
        readonly=True,
    )
    logger_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        domain="['|', ('pharma_is_temp_logger', '=', True), ('pharma_logger_type', '!=', False)]",
        string='Temperature Logger',
        help='Instrument or probe used to capture this reading.',
    )
    read_on = fields.Datetime(
        string='Reading Time',
        default=fields.Datetime.now,
        required=True,
        index=True,
    )
    value = fields.Float(
        string='Temperature (°C)',
        digits=(5, 2),
        required=True,
    )
    origin = fields.Selection(
        selection=[
            ('sensor', 'Fixed Sensor'),
            ('manual', 'Manual Entry'),
            ('file', 'File Import'),
            ('device', 'Device Capture'),
        ],
        default='manual',
        required=True,
    )
    import_ref = fields.Char(
        string='Import Reference',
        help='Identifies the source batch or filename for imported readings.',
    )
    file_checksum = fields.Char(
        index=True,
        readonly=True,
        help='SHA-256 hash of the uploaded logger file to prevent duplicate file imports.',
    )
    limit_min = fields.Float(
        string='Snapshot Min (°C)',
        digits=(5, 2),
        readonly=True,
    )
    limit_max = fields.Float(
        string='Snapshot Max (°C)',
        digits=(5, 2),
        readonly=True,
    )
    alert_min = fields.Float(
        string='Snapshot Alert Min (°C)',
        digits=(5, 2),
        readonly=True,
    )
    alert_max = fields.Float(
        string='Snapshot Alert Max (°C)',
        digits=(5, 2),
        readonly=True,
    )
    status = fields.Selection(
        selection=[
            ('in_range', 'In Range'),
            ('alert', 'Alert Level'),
            ('out_of_range', 'Out of Range'),
        ],
        string='Evaluation Status',
        default='in_range',
        required=True,
    )
    logger_calibration_state = fields.Selection(
        selection=[
            ('not_required', 'Not Required'),
            ('ok', 'Calibrated'),
            ('due_soon', 'Due Soon'),
            ('overdue', 'Out of Calibration'),
        ],
        string='Calibration at Measurement',
        readonly=True,
    )
    calibration_warning = fields.Boolean(
        default=False,
        help='True if logger was due soon for calibration at the time of recording.',
    )
    excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        string='Linked Excursion',
        ondelete='set null',
        index=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Shipment / Transfer',
        index=True,
        ondelete='set null',
        help='Linked delivery order or shipment when monitoring transit temperatures.',
    )

    @api.model
    def default_get(self, fields_list):
        """Preview snapshot limits and logger calibration when opened with default_point_id in context."""
        res = super().default_get(fields_list)
        point_id = res.get('point_id') or self.env.context.get('default_point_id')
        if point_id:
            point = self.env['pharma.cold.monitoring.point'].browse(point_id)
            if point.exists():
                limits = point._get_effective_limits()
                if 'limit_min' in fields_list:
                    res['limit_min'] = limits.get('temp_min')
                if 'limit_max' in fields_list:
                    res['limit_max'] = limits.get('temp_max')
                if 'alert_min' in fields_list:
                    res['alert_min'] = limits.get('alert_min')
                if 'alert_max' in fields_list:
                    res['alert_max'] = limits.get('alert_max')
                if 'logger_id' in fields_list and not res.get('logger_id') and point.logger_id:
                    res['logger_id'] = point.logger_id.id
                if 'logger_calibration_state' in fields_list:
                    logger = self.env['maintenance.equipment'].browse(res.get('logger_id')) or point.logger_id
                    if logger:
                        res['logger_calibration_state'] = getattr(logger, 'calibration_state', 'ok')
        return res

    @api.onchange('point_id', 'logger_id', 'picking_id')
    def _onchange_point_or_logger(self):
        """Preview effective limits and logger calibration state on the form before saving."""
        for rec in self:
            if rec.picking_id and not rec.logger_id and rec.picking_id.pharma_temp_logger_id:
                rec.logger_id = rec.picking_id.pharma_temp_logger_id
            if rec.point_id:
                if not rec.logger_id and rec.point_id.logger_id:
                    rec.logger_id = rec.point_id.logger_id
                limits = rec.point_id._get_effective_limits()
                rec.limit_min = limits.get('temp_min')
                rec.limit_max = limits.get('temp_max')
                rec.alert_min = limits.get('alert_min')
                rec.alert_max = limits.get('alert_max')
            logger = rec.logger_id or rec.point_id.logger_id
            if logger:
                rec.logger_calibration_state = getattr(logger, 'calibration_state', 'ok')
            else:
                rec.logger_calibration_state = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # If recorded for a specific stock transfer, ensure it is not already closed
            if vals.get('picking_id'):
                picking = self.env['stock.picking'].browse(vals['picking_id'])
                if picking.state in ('done', 'cancel') or picking.pharma_logger_stop_time:
                    raise UserError(self.env._(
                        "Transfer '%s' is already closed or packed (logger stopped). New transit temperature readings cannot be added.",
                        picking.name,
                    ))
                if not vals.get('point_id'):
                    point = picking._get_or_create_transit_monitoring_point()
                    vals['point_id'] = point.id

            point_id = vals.get('point_id') or self.env.context.get('default_point_id')
            if point_id and not vals.get('point_id'):
                vals['point_id'] = point_id
            if not vals.get('point_id'):
                raise UserError(self.env._("A Monitoring Point or Delivery/Transfer is required to record a reading."))
            point = self.env['pharma.cold.monitoring.point'].browse(vals['point_id'])
            if point and point.point_type == 'transit' and point.transit_status == 'close':
                raise UserError(self.env._(
                    "Transit monitoring point '%s' is closed. New transit temperature readings cannot be added.",
                    point.name,
                ))

            # Validate that transit transfers only use transit monitoring points
            if vals.get('picking_id') and point and point.point_type != 'transit':
                raise UserError(self.env._(
                    "GMP Compliance Error: Monitoring point '%(point)s' is a facility storage area (type: %(ptype)s). "
                    "In-transit shipment readings can only be recorded against dedicated Transit monitoring points.",
                    point=point.name,
                    ptype=dict(point._fields['point_type'].selection).get(point.point_type, point.point_type)
                ))

            logger = self.env['maintenance.equipment'].browse(vals.get('logger_id')) or point.logger_id
            if logger:
                vals['logger_id'] = logger.id
                cal_status = logger._pharma_check_logger_calibration()
                vals['logger_calibration_state'] = getattr(logger, 'calibration_state', 'ok')
                if cal_status == 'due_soon':
                    vals['calibration_warning'] = True
            elif point.logger_id:
                vals['logger_id'] = point.logger_id.id
                cal_status = point.logger_id._pharma_check_logger_calibration()
                vals['logger_calibration_state'] = getattr(point.logger_id, 'calibration_state', 'ok')
                if cal_status == 'due_soon':
                    vals['calibration_warning'] = True

            # Snapshot effective limits from monitoring point
            if point:
                limits = point._get_effective_limits()
                vals['limit_min'] = limits.get('temp_min')
                vals['limit_max'] = limits.get('temp_max')
                vals['alert_min'] = limits.get('alert_min')
                vals['alert_max'] = limits.get('alert_max')

        readings = super().create(vals_list)
        for reading in readings:
            reading.point_id._process_reading(reading)
        return readings

    @api.model
    def create_device_reading(self, point_id, value, read_on=None, logger_id=None, device_ref=None, picking_id=None):
        """API entry point for Device Capture (IoT sensors, serial probes, BLE loggers)."""
        vals = {
            'point_id': point_id,
            'value': float(value),
            'origin': 'device',
            'read_on': read_on or fields.Datetime.now(),
            'logger_id': logger_id,
            'import_ref': device_ref,
            'picking_id': picking_id,
        }
        return self.create(vals)

    def write(self, vals):
        """Readings are immutable for GMP data integrity."""
        # Allow internal system updates such as linking excursion_id or setting status or picking_id
        allowed_keys = {'excursion_id', 'status', 'picking_id'}
        if not set(vals.keys()).issubset(allowed_keys):
            raise UserError(self.env._(
                "GMP Data Integrity Violation: Temperature readings cannot be modified once recorded."
            ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_immutable_audit(self):
        """Prevent deletion of temperature audit trail."""
        raise UserError(self.env._(
            "GMP Data Integrity Violation: Temperature readings cannot be deleted. "
            "All measurements must be preserved in the audit log."
        ))

