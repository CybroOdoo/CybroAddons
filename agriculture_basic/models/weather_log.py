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


class AgricultureWeatherLog(models.Model):
    _name = 'agriculture.weather.log'
    _description = 'Weather Log'
    _order = 'date desc, id desc'
    _rec_name = 'date'

    farm_id = fields.Many2one('agriculture.farm', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='farm_id.company_id', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    temp_min = fields.Float(string='Min Temp (°C)', aggregator='min')
    temp_max = fields.Float(string='Max Temp (°C)', aggregator='max')
    rainfall = fields.Float(string='Rainfall (mm)')
    humidity = fields.Float(string='Humidity (%)', aggregator='avg')
    wind_speed = fields.Float(string='Wind (km/h)', aggregator='avg')
    notes = fields.Char()

    _farm_date_unique = models.Constraint(
        'unique(farm_id, date)', 'This farm already has a weather log for this day. Change that one instead.')

    @api.constrains('temp_min', 'temp_max', 'rainfall', 'humidity', 'wind_speed')
    def _check_values(self):
        for log in self:
            if log.temp_max < log.temp_min:
                raise ValidationError(self.env._("The maximum temperature cannot be below the minimum temperature."))
            if not 0 <= log.humidity <= 100:
                raise ValidationError(self.env._("The humidity must be between 0 and 100 %."))
            if log.rainfall < 0 or log.wind_speed < 0:
                raise ValidationError(self.env._("The rainfall and the wind speed cannot be negative."))


class AgricultureFarm(models.Model):
    _inherit = 'agriculture.farm'

    weather_log_ids = fields.One2many('agriculture.weather.log', 'farm_id', string='Weather Logs')
    weather_log_count = fields.Integer(compute='_compute_weather_log_count')

    @api.depends('weather_log_ids')
    def _compute_weather_log_count(self):
        counts = dict(self.env['agriculture.weather.log']._read_group(
            [('farm_id', 'in', self.ids)], ['farm_id'], ['__count']))
        for farm in self:
            farm.weather_log_count = counts.get(farm._origin, 0)

    def action_view_weather_logs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_weather_log')
        action['domain'] = [('farm_id', '=', self.id)]
        action['context'] = {'default_farm_id': self.id}
        return action
