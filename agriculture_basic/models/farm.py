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
from odoo.exceptions import UserError


class AgricultureFarm(models.Model):
    _name = 'agriculture.farm'
    _description = 'Farm'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'agriculture.short.code.mixin']
    _order = 'name'

    _short_code_company_uniq = models.Constraint(
        'UNIQUE(short_code, company_id)', 'This short code is already used by another farm in the company.')

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    manager_id = fields.Many2one('res.users', string='Farm Manager', tracking=True)
    user_ids = fields.Many2many(
        'res.users', 'agriculture_farm_user_rel', 'farm_id', 'user_id', string='Assigned Users',
        default=lambda self: [(4, self.env.uid)],
        help='Users who can see and work on this farm. Agriculture Managers see every farm.')
    warehouse_id = fields.Many2one(
        'stock.warehouse', string='Farm Warehouse', copy=False, check_company=True, ondelete='restrict',
        help='The warehouse used for this farm. It is created automatically when the farm is created.')
    stock_location_id = fields.Many2one(
        related='warehouse_id.lot_stock_id', string='Farm Stock Location', readonly=True)
    view_location_id = fields.Many2one(
        related='warehouse_id.view_location_id', string='Farm View Location', readonly=True)
    street = fields.Char()
    city = fields.Char()
    state_id = fields.Many2one('res.country.state', domain="[('country_id', '=?', country_id)]")
    country_id = fields.Many2one('res.country')
    block_ids = fields.One2many('agriculture.block', 'farm_id', string='Blocks')
    plot_ids = fields.One2many('agriculture.plot', 'farm_id', string='Plots')
    block_count = fields.Integer(compute='_compute_counts')
    plot_count = fields.Integer(compute='_compute_counts')
    total_area = fields.Float(string='Total Area (acres)', compute='_compute_total_area', store=True)
    notes = fields.Html()

    @api.model_create_multi
    def create(self, vals_list):
        farms = super().create(vals_list)
        # archived warehouses keep their name and code
        Warehouse = self.env['stock.warehouse'].sudo().with_context(active_test=False)
        for farm in farms:
            if farm.warehouse_id:
                continue
            base_code = (farm.short_code or 'FARM')[:5]
            code = base_code
            suffix = 1
            while Warehouse.search_count([('company_id', '=', farm.company_id.id), ('code', '=', code)]):
                tail = str(suffix)
                code = base_code[:5 - len(tail)] + tail
                suffix += 1
            name = self.env._('%s Warehouse', farm.name)
            if Warehouse.search_count([('company_id', '=', farm.company_id.id), ('name', '=', name)]):
                name = f'{name} ({code})'  # another farm has the same name; the code is unique
            warehouse = Warehouse.with_company(farm.company_id).create({
                'name': name,
                'code': code,
                'company_id': farm.company_id.id,
            })
            farm.sudo().warehouse_id = warehouse
        return farms

    @api.depends('block_ids', 'plot_ids')
    def _compute_counts(self):
        for farm in self:
            farm.block_count = len(farm.block_ids)
            farm.plot_count = len(farm.plot_ids)

    @api.depends('plot_ids.area')
    def _compute_total_area(self):
        for farm in self:
            farm.total_area = sum(farm.plot_ids.mapped('area'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_in_use(self):
        for farm in self:
            if farm.with_context(active_test=False).plot_ids:
                raise UserError(self.env._(
                    "Farm %s still has plots, so it cannot be deleted. Archive it instead.", farm.name))

    def action_view_plots(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Plots"),
            'res_model': 'agriculture.plot',
            'view_mode': 'list,form',
            'domain': [('farm_id', '=', self.id)],
            'context': {'default_farm_id': self.id},
        }


class AgricultureBlock(models.Model):
    _name = 'agriculture.block'
    _description = 'Farm Block'
    _order = 'farm_id, name'
    _rec_names_search = ['name', 'farm_id.name']

    name = fields.Char(required=True)
    farm_id = fields.Many2one('agriculture.farm', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='farm_id.company_id', store=True)
    plot_ids = fields.One2many('agriculture.plot', 'block_id', string='Plots')
    area = fields.Float(string='Area (acres)', compute='_compute_area', store=True)
    description = fields.Text()

    @api.depends('plot_ids.area')
    def _compute_area(self):
        for block in self:
            block.area = sum(block.plot_ids.mapped('area'))

    @api.depends('name', 'farm_id.name')
    def _compute_display_name(self):
        for block in self:
            block.display_name = f"{block.farm_id.name} / {block.name}" if block.farm_id else block.name
