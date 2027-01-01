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


class AgriculturePlot(models.Model):
    _name = 'agriculture.plot'
    _description = 'Plot / Field'
    _inherit = ['mail.thread']
    _order = 'farm_id, block_id, name'
    _rec_names_search = ['name', 'farm_id.name', 'block_id.name']

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    farm_id = fields.Many2one('agriculture.farm', required=True, ondelete='restrict', index=True, tracking=True)
    block_id = fields.Many2one('agriculture.block', domain="[('farm_id', '=', farm_id)]", tracking=True)
    company_id = fields.Many2one(related='farm_id.company_id', store=True)
    area = fields.Float(string='Area (acres)', required=True, tracking=True)
    soil_type = fields.Selection([
        ('sandy', 'Sandy'), ('loamy', 'Loamy'), ('clay', 'Clay'),
        ('silt', 'Silt'), ('red', 'Red'), ('black', 'Black'), ('other', 'Other'),
    ])
    water_source = fields.Selection([
        ('rain', 'Rain-fed'), ('canal', 'Canal'), ('well', 'Well / Borewell'),
        ('river', 'River'), ('pond', 'Pond / Tank'), ('drip', 'Drip System'),
    ])
    state = fields.Selection([
        ('available', 'Available'), ('occupied', 'Under Cultivation'),
        ('fallow', 'Fallow'), ('maintenance', 'Under Maintenance'),
    ], default='available', required=True, tracking=True)
    ownership = fields.Selection([('owned', 'Owned'), ('leased', 'Leased')], default='owned')
    allow_intercropping = fields.Boolean(
        tracking=True,
        help='Tick this when several crops are grown together on this plot. Crop cycles on the plot may '
             'then overlap in time.')
    location = fields.Char(string='Location Details', help='Landmark, survey number or directions to the plot.')
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    notes = fields.Text()

    @api.constrains('area')
    def _check_area(self):
        for plot in self:
            if plot.area <= 0:
                raise ValidationError(self.env._("Plot area must be greater than zero."))

    @api.constrains('block_id', 'farm_id')
    def _check_block_farm(self):
        for plot in self:
            if plot.block_id and plot.block_id.farm_id != plot.farm_id:
                raise ValidationError(self.env._("The block must belong to the plot's farm."))

    @api.constrains('area', 'farm_id')
    def _check_crop_cycles(self):
        """Editing a plot must not invalidate the crop cycles already planned or running on it."""
        Cycle = self.env['agriculture.crop.cycle'].sudo()
        for plot in self:
            cycles = Cycle.search([('plot_id', '=', plot.id), ('state', 'in', ('draft', 'confirmed', 'growing'))])
            if any(cycle.farm_id != plot.farm_id for cycle in cycles):
                raise ValidationError(self.env._("A plot with open crop cycles cannot be moved to another farm."))
            if any(cycle.area > plot.area for cycle in cycles):
                raise ValidationError(self.env._("The plot area cannot be smaller than the area of its open crop cycles."))

    @api.depends('name', 'farm_id.name', 'block_id.name')
    def _compute_display_name(self):
        for plot in self:
            parts = [plot.farm_id.name, plot.block_id.name, plot.name]
            plot.display_name = ' / '.join(part for part in parts if part)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        used = self.env['agriculture.crop.cycle'].sudo().with_context(active_test=False).search_count(
            [('plot_id', 'in', self.ids)])
        if used:
            raise UserError(self.env._("A plot with crop cycles cannot be deleted. Archive it instead."))
