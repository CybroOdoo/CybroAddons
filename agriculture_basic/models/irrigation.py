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
from odoo.exceptions import UserError, ValidationError


class AgricultureFieldActivity(models.Model):
    _inherit = 'agriculture.field.activity'

    irrigation_method = fields.Selection([
        ('flood', 'Flood'), ('furrow', 'Furrow'), ('drip', 'Drip'), ('sprinkler', 'Sprinkler'),
        ('manual', 'Manual / Hose'),
    ], string='Method')
    irrigation_hours = fields.Float(string='Duration (hours)')
    water_used = fields.Float(string='Water Used (m³)')

    @api.constrains('irrigation_hours', 'water_used')
    def _check_irrigation(self):
        if any(activity.irrigation_hours < 0 or activity.water_used < 0 for activity in self):
            raise ValidationError(self.env._("The duration and the water used cannot be negative."))

    def _check_before_done(self):
        res = super()._check_before_done()
        # whoever does not see the irrigation fields cannot be asked to fill them in
        if (self.category == 'irrigation' and self.water_used <= 0
                and self.env.user.has_group('agriculture_basic.group_feature_irrigation')):
            raise UserError(self.env._("Enter the water used for %s first.", self.name))
        return res


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    irrigation_count = fields.Integer(string='Irrigations Done', compute='_compute_water')
    water_used = fields.Float(string='Water Used (m³)', compute='_compute_water')
    water_per_acre = fields.Float(string='Water per Acre (m³)', compute='_compute_water')

    @api.depends('field_activity_ids.state', 'field_activity_ids.category', 'field_activity_ids.water_used', 'area')
    def _compute_water(self):
        for cycle in self:
            irrigations = cycle.field_activity_ids.filtered(
                lambda activity: activity.state == 'done' and activity.category == 'irrigation')
            cycle.irrigation_count = len(irrigations)
            cycle.water_used = sum(irrigations.mapped('water_used'))
            cycle.water_per_acre = cycle.water_used / cycle.area if cycle.area else 0.0
