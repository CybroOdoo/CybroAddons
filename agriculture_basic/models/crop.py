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


class AgricultureSoilType(models.Model):
    _name = 'agriculture.soil.type'
    _description = 'Soil Type'
    _order = 'name'

    name = fields.Char(required=True)
    code = fields.Char(required=True, help='Matches the value of the plot Soil Type field.')

    _code_uniq = models.Constraint('UNIQUE(code)', 'The soil type code must be unique.')


class AgricultureCrop(models.Model):
    _name = 'agriculture.crop'
    _description = 'Crop'
    _inherit = ['agriculture.short.code.mixin']
    _order = 'name'

    _short_code_company_uniq = models.Constraint(
        'UNIQUE(short_code, company_id)', 'This short code is already used by another crop in the company.')

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    image_1920 = fields.Image(string='Image', max_width=1920, max_height=1920)
    image_128 = fields.Image(string='Image 128', related='image_1920', max_width=128, max_height=128, store=True)
    category = fields.Selection([
        ('cereal', 'Cereal'), ('vegetable', 'Vegetable'), ('fruit', 'Fruit'),
        ('pulse', 'Pulse'), ('oilseed', 'Oilseed'), ('cash', 'Cash Crop'),
        ('fodder', 'Fodder'), ('other', 'Other'),
    ])
    product_tmpl_id = fields.Many2one(
        'product.template', string='Produce Product',
        help='Product received into stock when this crop is harvested.')
    crop_type = fields.Selection(
        [('seasonal', 'Seasonal (one harvest)'), ('perennial', 'Perennial (tree / vine)')],
        default='seasonal', required=True)
    soil_type_ids = fields.Many2many(
        'agriculture.soil.type', string='Supported Soil Types',
        help='Soils this crop grows well in. Used for planning; leave empty if any soil is fine.')
    duration_days = fields.Integer(string='Typical Duration (days)')
    variety_ids = fields.One2many('agriculture.crop.variety', 'crop_id', string='Varieties')
    stage_ids = fields.One2many('agriculture.growth.stage', 'crop_id', string='Growth Stages')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        used = self.env['agriculture.crop.cycle'].sudo().with_context(active_test=False)._read_group(
            [('crop_id', 'in', self.ids)], ['crop_id'], ['__count'])
        if used:
            raise UserError(self.env._(
                "Crop %s is used by crop cycles, so it cannot be deleted. Archive it instead.",
                used[0][0].name))


class AgricultureCropVariety(models.Model):
    _name = 'agriculture.crop.variety'
    _description = 'Crop Variety'
    _order = 'crop_id, name'

    name = fields.Char(required=True)
    crop_id = fields.Many2one('agriculture.crop', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='crop_id.company_id', store=True)
    maturity_days = fields.Integer()
    expected_yield_per_acre = fields.Float(string='Expected Yield / Acre')
    notes = fields.Text()


class AgricultureGrowthStage(models.Model):
    _name = 'agriculture.growth.stage'
    _description = 'Crop Growth Stage'
    _order = 'crop_id, sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    crop_id = fields.Many2one('agriculture.crop', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='crop_id.company_id', store=True)
    typical_days = fields.Integer(string='Typical Duration (days)')
    color = fields.Integer()


class AgricultureSeason(models.Model):
    _name = 'agriculture.season'
    _description = 'Cropping Season'
    _order = 'date_start desc'

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_start = fields.Date(required=True)
    date_end = fields.Date(required=True)
    active = fields.Boolean(default=True)

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for season in self:
            if season.date_end < season.date_start:
                raise ValidationError(self.env._("The season cannot end before it starts."))
