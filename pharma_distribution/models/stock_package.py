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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class StockPackage(models.Model):
    """Extend stock.package with temperature storage controls and product compatibility validation."""
    _inherit = 'stock.package'

    is_storage = fields.Boolean(
        string='Temperature Controlled',
        default=False,
        help='Enable this to configure required storage temperature boundaries for this package.'
    )
    min_temperature = fields.Float(
        string='Minimum Temperature (°C)',
        help='Minimum permissible storage temperature in Celsius for this package.'
    )
    max_temperature = fields.Float(
        string='Maximum Temperature (°C)',
        help='Maximum permissible storage temperature in Celsius for this package.'
    )
    storage_condition_display = fields.Char(
        string='Storage Condition',
        compute='_compute_storage_condition_display',
        store=True,
        help='Formatted storage condition string (e.g. "Store 2–8°C").'
    )

    @api.depends('is_storage', 'min_temperature', 'max_temperature')
    def _compute_storage_condition_display(self):
        """Format minimum and maximum temperature into a readable storage condition string."""
        for rec in self:
            if rec.is_storage:
                min_val = f"{rec.min_temperature:.0f}" if rec.min_temperature.is_integer() else f"{rec.min_temperature:g}"
                max_val = f"{rec.max_temperature:.0f}" if rec.max_temperature.is_integer() else f"{rec.max_temperature:g}"
                rec.storage_condition_display = f"Store {min_val}–{max_val}°C"
            else:
                rec.storage_condition_display = False

    @api.constrains('is_storage', 'min_temperature', 'max_temperature')
    def _check_package_temperature_range(self):
        """Validate that minimum temperature does not exceed maximum temperature when storage is enabled."""
        for rec in self:
            if rec.is_storage and rec.min_temperature > rec.max_temperature:
                raise ValidationError(self.env._(
                    "Minimum Temperature (%(min)s°C) cannot exceed Maximum Temperature (%(max)s°C) on package '%(package)s'.",
                    min=rec.min_temperature,
                    max=rec.max_temperature,
                    package=rec.display_name or rec.name
                ))

    @api.onchange('package_type_id')
    def _onchange_package_type_id_storage(self):
        """Inherit temperature settings when package type is selected."""
        if self.package_type_id and self.package_type_id.is_storage:
            self.is_storage = True
            self.min_temperature = self.package_type_id.min_temperature
            self.max_temperature = self.package_type_id.max_temperature

    @api.model_create_multi
    def create(self, vals_list):
        """Default temperature settings from package type if not explicitly set."""
        for vals in vals_list:
            if vals.get('package_type_id') and not vals.get('is_storage'):
                pack_type = self.env['stock.package.type'].browse(vals['package_type_id'])
                if pack_type.is_storage:
                    vals['is_storage'] = True
                    vals.setdefault('min_temperature', pack_type.min_temperature)
                    vals.setdefault('max_temperature', pack_type.max_temperature)
        return super().create(vals_list)


class StockPackageType(models.Model):
    """Extend stock.package.type with default temperature storage parameters."""
    _inherit = 'stock.package.type'

    is_storage = fields.Boolean(
        string='Temperature Controlled',
        default=False,
        help='Enable this to configure default required storage temperature boundaries for this package type.'
    )
    min_temperature = fields.Float(
        string='Minimum Temperature (°C)',
        help='Minimum permissible storage temperature in Celsius for this package type.'
    )
    max_temperature = fields.Float(
        string='Maximum Temperature (°C)',
        help='Maximum permissible storage temperature in Celsius for this package type.'
    )
    storage_condition_display = fields.Char(
        string='Storage Condition',
        compute='_compute_storage_condition_display',
        store=True,
        help='Formatted storage condition string (e.g. "Store 2–8°C").'
    )

    @api.depends('is_storage', 'min_temperature', 'max_temperature')
    def _compute_storage_condition_display(self):
        """Format minimum and maximum temperature into a readable storage condition string."""
        for rec in self:
            if rec.is_storage:
                min_val = f"{rec.min_temperature:.0f}" if rec.min_temperature.is_integer() else f"{rec.min_temperature:g}"
                max_val = f"{rec.max_temperature:.0f}" if rec.max_temperature.is_integer() else f"{rec.max_temperature:g}"
                rec.storage_condition_display = f"Store {min_val}–{max_val}°C"
            else:
                rec.storage_condition_display = False

    @api.constrains('is_storage', 'min_temperature', 'max_temperature')
    def _check_package_type_temperature_range(self):
        """Validate that minimum temperature does not exceed maximum temperature when storage is enabled."""
        for rec in self:
            if rec.is_storage and rec.min_temperature > rec.max_temperature:
                raise ValidationError(self.env._(
                    "Minimum Temperature (%(min)s°C) cannot exceed Maximum Temperature (%(max)s°C) on package type '%(name)s'.",
                    min=rec.min_temperature,
                    max=rec.max_temperature,
                    name=rec.display_name or rec.name
                ))

