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
from odoo.fields import Domain


class MaintenanceEquipmentCategory(models.Model):
    _inherit = 'maintenance.equipment.category'

    agri_equipment = fields.Boolean(
        string='Farm Machinery', help='Equipment of this category is ticked as farm machinery.')


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    agri_equipment = fields.Boolean(
        string='Farm Machinery', help='Hours of use on the farm are logged for farm machinery only. '
                                      'Choosing a farm category ticks it.')
    agri_ownership = fields.Selection([('owned', 'Owned'), ('rented', 'Rented')], string='Ownership', default='owned')
    agri_hourly_rate = fields.Monetary(
        string='Hourly Rate', currency_field='agri_currency_id',
        help='What one hour of use costs: fuel, wear, rent. New usage records start with this rate.')
    agri_currency_id = fields.Many2one('res.currency', compute='_compute_agri_currency_id')
    agri_farm_ids = fields.Many2many(
        'agriculture.farm', 'agri_equipment_farm_rel', 'equipment_id', 'farm_id', string='Farms',
        help='The farms this machine works on. Leave it empty for every farm.')
    agri_usage_ids = fields.One2many('agriculture.equipment.usage', 'equipment_id', string='Equipment Usage')
    agri_hours_used = fields.Float(string='Hours Used', compute='_compute_agri_hours_used')
    agri_status = fields.Selection(
        [('available', 'Available'), ('repair', 'Under Repair')], string='Status',
        compute='_compute_agri_maintenance', compute_sudo=True, search='_search_agri_status',
        help='A machine is under repair while it has an open corrective maintenance request.')
    agri_repair_cost = fields.Monetary(
        string='Repairs and Services', currency_field='agri_currency_id',
        compute='_compute_agri_maintenance', compute_sudo=True,
        help='The cost noted on the maintenance requests of this machine.')

    # a farm category ticks Farm Machinery, another category does not untick it
    @api.onchange('category_id')
    def _onchange_category_id_agri_equipment(self):
        if self.category_id.agri_equipment:
            self.agri_equipment = True

    @api.model_create_multi
    def create(self, vals_list):
        Category = self.env['maintenance.equipment.category']
        for vals in vals_list:
            if 'agri_equipment' not in vals and Category.browse(vals.get('category_id')).agri_equipment:
                vals['agri_equipment'] = True
        return super().create(vals_list)

    def write(self, vals):
        if 'agri_equipment' not in vals and vals.get('category_id') \
                and self.env['maintenance.equipment.category'].browse(vals['category_id']).agri_equipment:
            vals = {**vals, 'agri_equipment': True}
        return super().write(vals)

    @api.depends('company_id')
    def _compute_agri_currency_id(self):
        for equipment in self:
            equipment.agri_currency_id = (equipment.company_id or self.env.company).currency_id

    @api.depends('agri_usage_ids.hours')
    def _compute_agri_hours_used(self):
        for equipment in self:
            equipment.agri_hours_used = sum(equipment.agri_usage_ids.mapped('hours'))

    @api.depends('maintenance_ids.state', 'maintenance_ids.stage_id.fold', 'maintenance_ids.maintenance_type',
                 'maintenance_ids.agri_cost')
    def _compute_agri_maintenance(self):
        for equipment in self:
            requests = equipment.maintenance_ids.filtered(lambda request: request.state != 'cancelled')
            # the closing stages, Repaired and Scrap, are the folded ones
            is_open = any(request.maintenance_type == 'corrective' and request.state != 'done'
                          and not request.stage_id.fold for request in requests)
            equipment.agri_status = 'repair' if is_open else 'available'
            equipment.agri_repair_cost = sum(requests.mapped('agri_cost'))

    def _search_agri_status(self, operator, value):
        # Odoo turns every other operator into 'in' or negates it
        if operator != 'in':
            return NotImplemented
        # the same test as in _compute_agri_maintenance()
        broken = self.env['maintenance.request'].sudo().search([
            ('equipment_id', '!=', False), ('maintenance_type', '=', 'corrective'),
            ('state', 'not in', ('done', 'cancelled')), ('stage_id.fold', '=', False)]).equipment_id
        domain = Domain.FALSE
        if 'repair' in value:
            domain |= Domain('id', 'in', broken.ids)
        if 'available' in value:
            domain |= Domain('id', 'not in', broken.ids)
        return domain

    @api.constrains('agri_hourly_rate')
    def _check_agri_hourly_rate(self):
        if any(equipment.agri_hourly_rate < 0 for equipment in self):
            raise ValidationError(self.env._("The hourly rate cannot be negative."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_agri_used(self):
        if self.env['agriculture.equipment.usage'].sudo().search_count([('equipment_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._("This machine has hours of use. Archive it instead of deleting it."))

    def action_view_agri_usage(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_equipment_usage')
        action['domain'] = [('equipment_id', '=', self.id)]
        action['context'] = {'default_equipment_id': self.id}
        return action


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    agri_equipment = fields.Boolean(related='equipment_id.agri_equipment')
    agri_currency_id = fields.Many2one(related='company_id.currency_id', string='Farm Currency')
    agri_cost = fields.Monetary(
        string='Cost', currency_field='agri_currency_id', help='What the repair or service cost.')


class AgricultureEquipmentUsage(models.Model):
    _name = 'agriculture.equipment.usage'
    _description = 'Equipment Usage'
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', copy=False, readonly=True, default='New')
    equipment_id = fields.Many2one(
        'maintenance.equipment', string='Machine', required=True, index=True, ondelete='restrict', check_company=True,
        domain="[('agri_equipment', '=', True), ('agri_status', '=', 'available'), "
               "'|', ('agri_farm_ids', '=', False), ('agri_farm_ids', 'in', [farm_id])]")
    date = fields.Date(required=True, default=fields.Date.context_today)
    activity_id = fields.Many2one(
        'agriculture.field.activity', string='Field Activity', index='btree_not_null', ondelete='cascade',
        domain="[('cycle_id', '=', cycle_id)]")
    harvest_id = fields.Many2one(
        'agriculture.harvest', index='btree_not_null', ondelete='cascade',
        domain="[('cycle_id', '=', cycle_id)]")
    cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', required=True, index=True, ondelete='restrict',
        compute='_compute_cycle_id', store=True, readonly=False, precompute=True,
        domain=[('state', 'in', ('confirmed', 'growing', 'harvested'))])
    farm_id = fields.Many2one(related='cycle_id.farm_id', store=True)
    company_id = fields.Many2one(related='cycle_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    hours = fields.Float(required=True, default=1.0)
    rate = fields.Monetary(
        string='Hourly Rate', compute='_compute_rate', store=True, readonly=False, precompute=True, aggregator='avg')
    cost = fields.Monetary(
        compute='_compute_cost', store=True,
        help='Hours x hourly rate. It is charged to the crop cycle when the field activity or harvest is done.')
    notes = fields.Char()

    @api.depends('activity_id.cycle_id', 'harvest_id.cycle_id')
    def _compute_cycle_id(self):
        for usage in self:
            usage.cycle_id = usage.activity_id.cycle_id or usage.harvest_id.cycle_id or usage.cycle_id

    @api.depends('equipment_id')
    def _compute_rate(self):
        for usage in self:
            usage.rate = usage.equipment_id.agri_hourly_rate

    @api.depends('hours', 'rate')
    def _compute_cost(self):
        for usage in self:
            usage.cost = usage.hours * usage.rate

    @api.constrains('hours', 'rate')
    def _check_hours(self):
        for usage in self:
            if not 0 < usage.hours <= 24:
                raise ValidationError(self.env._("The hours must be more than 0 and at most 24. Add one line per day."))
            if usage.rate < 0:
                raise ValidationError(self.env._("The hourly rate cannot be negative."))

    @api.constrains('cycle_id', 'activity_id', 'harvest_id')
    def _check_same_cycle(self):
        for usage in self:
            if (usage.activity_id.cycle_id | usage.harvest_id.cycle_id) - usage.cycle_id:
                raise ValidationError(self.env._("The field activity and the harvest must be of the chosen crop cycle."))

    @api.constrains('equipment_id', 'cycle_id')
    def _check_equipment(self):
        for usage in self.sudo():
            machine = usage.equipment_id
            if not machine.agri_equipment:
                raise ValidationError(self.env._("%s is not ticked as farm machinery.", machine.name))
            if machine.agri_farm_ids and usage.farm_id not in machine.agri_farm_ids:
                raise ValidationError(self.env._(
                    "%(machine)s does not work on %(farm)s. Its farms are: %(farms)s.",
                    machine=machine.name, farm=usage.farm_id.name, farms=', '.join(machine.agri_farm_ids.mapped('name'))))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.equipment.usage') or 'New'
        return super().create(vals_list)


class AgricultureFieldActivity(models.Model):
    _inherit = 'agriculture.field.activity'

    equipment_usage_ids = fields.One2many('agriculture.equipment.usage', 'activity_id')

    @api.model
    def _get_fields_open_when_done(self):
        # like the hours of the workers, those of the machines are often written down after the work
        return super()._get_fields_open_when_done() | {'equipment_usage_ids'}


class AgricultureHarvest(models.Model):
    _inherit = 'agriculture.harvest'

    equipment_usage_ids = fields.One2many('agriculture.equipment.usage', 'harvest_id')


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    equipment_usage_ids = fields.One2many('agriculture.equipment.usage', 'cycle_id')
    machine_hours = fields.Float(compute='_compute_machine_hours')

    @api.depends('equipment_usage_ids.hours')
    def _compute_machine_hours(self):
        for cycle in self:
            cycle.machine_hours = sum(cycle.equipment_usage_ids.mapped('hours'))

    def action_view_equipment_usage(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_equipment_usage')
        action['domain'] = [('cycle_id', '=', self.id)]
        action['context'] = {'default_cycle_id': self.id}
        return action
