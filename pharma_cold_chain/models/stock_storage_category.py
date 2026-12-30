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
from odoo.exceptions import ValidationError


class StockStorageCategory(models.Model):
    """Extends Storage Category with temperature specifications and hold location."""
    _inherit = 'stock.storage.category'

    pharma_temp_min = fields.Float(
        string='Min Temp (°C)',
        digits=(5, 2),
        help='Minimum acceptable storage temperature in Celsius.',
    )
    pharma_temp_max = fields.Float(
        string='Max Temp (°C)',
        digits=(5, 2),
        help='Maximum acceptable storage temperature in Celsius.',
    )
    pharma_alert_min = fields.Float(
        string='Alert Min (°C)',
        digits=(5, 2),
        help='Lower warning threshold. Readings between Min and Alert Min trigger an early warning.',
    )
    pharma_alert_max = fields.Float(
        string='Alert Max (°C)',
        digits=(5, 2),
        help='Upper warning threshold. Readings between Alert Max and Max trigger an early warning.',
    )
    pharma_excursion_minutes = fields.Integer(
        string='Tolerance Duration (Mins)',
        default=15,
        help='Maximum cumulative minutes temperature may stay outside permitted limits before an excursion is declared.',
    )
    pharma_hold_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Temperature Hold Location',
        domain="[('usage', '=', 'internal')]",
        help='Dedicated location where stock affected by temperature excursion in this storage class is moved.',
    )
    pharma_is_cold_chain = fields.Boolean(
        string='Is Cold Chain',
        compute='_compute_pharma_is_cold_chain',
        store=True,
        help='Indicates whether this storage class enforces controlled cold chain temperatures.',
    )
    storage_condition_display = fields.Char(
        string='Storage Condition',
        compute='_compute_storage_condition_display',
        store=True,
        help='Computed human-readable storage condition from min and max temperature boundaries.',
    )

    @api.depends('pharma_temp_min', 'pharma_temp_max')
    def _compute_pharma_is_cold_chain(self):
        for rec in self:
            has_range = bool(rec.pharma_temp_min or rec.pharma_temp_max)
            rec.pharma_is_cold_chain = has_range and rec.pharma_temp_min < 15.0

    @api.depends('pharma_temp_min', 'pharma_temp_max', 'pharma_is_cold_chain')
    def _compute_storage_condition_display(self):
        """Format minimum and maximum temperature into a readable storage condition string."""
        for rec in self:
            if rec.pharma_is_cold_chain or rec.pharma_temp_min or rec.pharma_temp_max:
                min_val = f"{rec.pharma_temp_min:.0f}" if rec.pharma_temp_min.is_integer() else f"{rec.pharma_temp_min:g}"
                max_val = f"{rec.pharma_temp_max:.0f}" if rec.pharma_temp_max.is_integer() else f"{rec.pharma_temp_max:g}"
                rec.storage_condition_display = f"Store {min_val}–{max_val}°C"
            else:
                rec.storage_condition_display = False

    @api.constrains(
        'pharma_temp_min', 'pharma_temp_max',
        'pharma_alert_min', 'pharma_alert_max',
        'pharma_excursion_minutes'
    )
    def _check_pharma_temp_limits(self):
        for rec in self:
            if rec.pharma_is_cold_chain or rec.pharma_temp_min or rec.pharma_temp_max:
                if rec.pharma_temp_min > rec.pharma_temp_max:
                    raise ValidationError(self.env._(
                        "Storage class '%(name)s': Minimum temperature (%(min)s°C) cannot exceed maximum temperature (%(max)s°C).",
                        name=rec.name, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_alert_min and (rec.pharma_alert_min < rec.pharma_temp_min or rec.pharma_alert_min > rec.pharma_temp_max):
                    raise ValidationError(self.env._(
                        "Storage class '%(name)s': Alert Min (%(alert)s°C) must be within the permitted range [%(min)s°C - %(max)s°C].",
                        name=rec.name, alert=rec.pharma_alert_min, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_alert_max and (rec.pharma_alert_max < rec.pharma_temp_min or rec.pharma_alert_max > rec.pharma_temp_max):
                    raise ValidationError(self.env._(
                        "Storage class '%(name)s': Alert Max (%(alert)s°C) must be within the permitted range [%(min)s°C - %(max)s°C].",
                        name=rec.name, alert=rec.pharma_alert_max, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_alert_min and rec.pharma_alert_max and rec.pharma_alert_min > rec.pharma_alert_max:
                    raise ValidationError(self.env._(
                        "Storage class '%(name)s': Alert Min cannot exceed Alert Max.",
                        name=rec.name))
                if rec.pharma_excursion_minutes < 0:
                    raise ValidationError(self.env._(
                        "Storage class '%(name)s': Tolerance duration cannot be negative.",
                        name=rec.name))

    def _sync_temperature_hold_flag(self):
        """Ensure any location selected as a storage class hold area has Temperature Hold Location enabled."""
        locations = self.mapped('pharma_hold_location_id').filtered(
            lambda loc: not loc.pharma_is_temperature_hold
        )
        if locations:
            locations.sudo().write({'pharma_is_temperature_hold': True})

    @api.model_create_multi
    def create(self, vals_list):
        categories = super().create(vals_list)
        categories._sync_temperature_hold_flag()
        return categories

    def write(self, vals):
        res = super().write(vals)
        if 'pharma_hold_location_id' in vals:
            self._sync_temperature_hold_flag()
        return res

