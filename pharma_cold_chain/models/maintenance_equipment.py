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
from odoo.addons.base.models.res_partner import _tz_get
from odoo.exceptions import UserError


class MaintenanceEquipment(models.Model):
    """Adds temperature logger specifications and calibration verification for cold chain."""
    _inherit = 'maintenance.equipment'

    pharma_is_temp_logger = fields.Boolean(
        string='Is Temperature Logger',
        compute='_compute_pharma_is_temp_logger',
        store=True,
        readonly=False,
        help='Indicates whether this equipment is deployed as a cold chain temperature logger or sensor.',
    )
    pharma_logger_type = fields.Selection(
        selection=[
            ('fixed_sensor', 'Fixed Cold Room / Storage Sensor'),
            ('data_logger', 'Portable Temperature Data Logger'),
            ('wireless_ble', 'Wireless / IoT Temperature Sensor'),
            ('manual_thermometer', 'Certified Manual Thermometer'),
        ],
        string='Logger Type',
        help='Classifies the temperature monitoring device or probe.',
    )
    pharma_logger_interval_min = fields.Integer(
        string='Logging Interval (Mins)',
        default=15,
        help='Configured interval in minutes between temperature readings.',
    )
    pharma_logger_date_format = fields.Char(
        string='Export Date/Time Format',
        default='%Y-%m-%d %H:%M:%S',
        help='Fixed Python strptime format exported by this logger (prevents dd/mm vs mm/dd ambiguity).',
    )
    pharma_logger_tz = fields.Selection(
        selection=_tz_get,
        string='Logger Timezone',
        default=lambda self: self.env.user.tz or 'UTC',
        help='Timezone used by this logger when writing timestamps in exported files.',
    )
    pharma_logger_temp_unit = fields.Selection(
        selection=[('c', 'Celsius (°C)'), ('f', 'Fahrenheit (°F)')],
        string='Temperature Unit',
        default='c',
        help='Temperature unit exported by this logger.',
    )
    pharma_temp_probe_min = fields.Float(
        string='Probe Min Temp (°C)',
        digits=(5, 2),
        default=-40.0,
        help='Lowest measurable temperature of the sensor probe.',
    )
    pharma_temp_probe_max = fields.Float(
        string='Probe Max Temp (°C)',
        digits=(5, 2),
        default=85.0,
        help='Highest measurable temperature of the sensor probe.',
    )

    pharma_monitoring_point_ids = fields.One2many(
        comodel_name='pharma.cold.monitoring.point',
        inverse_name='logger_id',
        string='Monitoring Points',
        help='Cold chain monitoring points where this logger is deployed.',
    )

    @api.depends('pharma_logger_type')
    def _compute_pharma_is_temp_logger(self):
        for rec in self:
            rec.pharma_is_temp_logger = bool(rec.pharma_logger_type)

    def _pharma_check_logger_calibration(self):
        """Enforces GMP calibration check before recording temperature measurements.

        Overdue loggers are refused immediately with a UserError.
        Loggers due soon return a warning status.
        """
        self.ensure_one()
        # calibration_state comes from pharma_equipment_maintenance: 'ok', 'due_soon', 'overdue', 'not_required'
        state = getattr(self, 'calibration_state', 'ok')
        if state == 'overdue':
            raise UserError(self.env._(
                "GMP Violation: Temperature Logger '%(name)s' is OUT OF CALIBRATION.\n\n"
                "In compliance with GMP quality regulations, only calibrated instruments "
                "may be used for cold chain monitoring. Recalibrate and verify this equipment before use.",
                name=self.display_name
            ))
        elif state == 'due_soon':
            return 'due_soon'
        return 'ok'

