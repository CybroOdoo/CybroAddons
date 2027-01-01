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


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    agri_crop_id = fields.Many2one(
        'agriculture.crop', string='Seed of Crop', index='btree_not_null',
        help='The crop this seed grows. It cannot be used on the crop cycle of another crop.')
    agri_variety_id = fields.Many2one(
        'agriculture.crop.variety', string='Seed Variety', domain="[('crop_id', '=', agri_crop_id)]")
    agri_seed_rate = fields.Float(
        string='Seed Rate per Acre', digits='Product Unit',
        help='How much seed one acre needs, in the unit of the product. It suggests the quantity on a field activity.')

    @api.onchange('agri_crop_id')
    def _onchange_agri_crop_id(self):
        if self.agri_variety_id.crop_id != self.agri_crop_id:
            self.agri_variety_id = False

    @api.constrains('agri_crop_id', 'agri_variety_id')
    def _check_agri_variety(self):
        for product in self.filtered('agri_variety_id'):
            if product.agri_variety_id.crop_id != product.agri_crop_id:
                raise ValidationError(self.env._(
                    "Variety %(variety)s does not belong to the crop of seed %(seed)s.",
                    variety=product.agri_variety_id.name, seed=product.name))

    @api.constrains('agri_seed_rate')
    def _check_agri_seed_rate(self):
        if any(product.agri_seed_rate < 0 for product in self):
            raise ValidationError(self.env._("The seed rate cannot be negative."))


class AgricultureFieldActivity(models.Model):
    _inherit = 'agriculture.field.activity'

    def _check_before_done(self):
        """Seed of another crop or variety is not sown on this cycle."""
        res = super()._check_before_done()
        cycle = self.cycle_id
        for seed in self.input_ids.product_id.filtered(lambda product: product.agri_type == 'seed'):
            if seed.agri_crop_id and seed.agri_crop_id != cycle.crop_id:
                raise UserError(self.env._(
                    "%(seed)s is seed of %(seed_crop)s, but %(cycle)s grows %(crop)s.",
                    seed=seed.display_name, seed_crop=seed.agri_crop_id.name, cycle=cycle.name,
                    crop=cycle.crop_id.name))
            if seed.agri_variety_id and cycle.variety_id and seed.agri_variety_id != cycle.variety_id:
                raise UserError(self.env._(
                    "%(seed)s is the variety %(seed_variety)s, but %(cycle)s grows %(variety)s.",
                    seed=seed.display_name, seed_variety=seed.agri_variety_id.name, cycle=cycle.name,
                    variety=cycle.variety_id.name))
        return res


class AgricultureFieldActivityInput(models.Model):
    _inherit = 'agriculture.field.activity.input'

    variety_id = fields.Many2one(related='activity_id.cycle_id.variety_id', string='Variety', store=True)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        res = super()._onchange_product_id()
        area = self.activity_id.cycle_id.area
        if self.product_id.agri_type == 'seed' and self.product_id.agri_seed_rate and area:
            self.quantity = self.product_id.agri_seed_rate * area
        return res


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    seed_line_count = fields.Integer(string='Seed Used', compute='_compute_seed_line_count')

    @api.depends('field_activity_ids.input_ids.state', 'field_activity_ids.input_ids.agri_type')
    def _compute_seed_line_count(self):
        for cycle in self:
            cycle.seed_line_count = len(cycle.field_activity_ids.input_ids.filtered(
                lambda line: line.state == 'done' and line.agri_type == 'seed'))

    def action_view_seed_usage(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_seed_usage')
        action['domain'] = [('state', '=', 'done'), ('agri_type', '=', 'seed'), ('cycle_id', '=', self.id)]
        return action
