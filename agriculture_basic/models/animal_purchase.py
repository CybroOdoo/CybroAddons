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
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .livestock import SPECIES
from .livestock_trade import LIVESTOCK, _line_qty


class AgricultureAnimal(models.Model):
    _inherit = 'agriculture.animal'

    purchase_line_id = fields.Many2one(
        'purchase.order.line', string='Purchase Order Line', copy=False, readonly=True, index='btree_not_null',
        ondelete='set null')
    purchase_order_id = fields.Many2one(related='purchase_line_id.order_id', string='Purchase Order')


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    agri_animal_ids = fields.One2many(
        'agriculture.animal', 'purchase_line_id', string='Animals', readonly=True, context={'active_test': False})
    agri_animals_left = fields.Integer(
        string='Animals to Register', compute='_compute_agri_animals_left', compute_sudo=True,
        help='Animals received that are not in the animal register yet.')

    @api.depends('product_id')
    @api.depends_context('agri_show_product')
    def _compute_display_name(self):
        res = super()._compute_display_name()
        if self.env.context.get('agri_show_product'):
            for line in self:
                line.display_name = line.product_id.display_name or line.display_name
        return res

    @api.depends('product_id.agri_type', 'qty_received', 'agri_animal_ids')
    def _compute_agri_animals_left(self):
        for line in self:
            received = int(_line_qty(line, line.qty_received)) if line.product_id.agri_type == LIVESTOCK else 0
            line.agri_animals_left = max(received - len(line.agri_animal_ids), 0)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    agri_animal_count = fields.Integer(string='Animals', compute='_compute_agri_animals', compute_sudo=True)
    agri_can_create_animals = fields.Boolean(compute='_compute_agri_animals', compute_sudo=True)

    @api.depends('order_line.agri_animals_left', 'order_line.agri_animal_ids')
    @api.depends_context('uid')
    def _compute_agri_animals(self):
        # compute_sudo keeps the user, so these are the groups of the person looking at the order
        allowed = (self.env.user.has_group('agriculture_basic.group_agri_user')
                   and self.env.user.has_group('agriculture_basic.group_feature_animal'))
        for order in self:
            order.agri_animal_count = len(order.order_line.agri_animal_ids)
            order.agri_can_create_animals = allowed and any(line.agri_animals_left for line in order.order_line)

    def action_agri_create_animals(self):
        self.ensure_one()
        line = self.order_line.filtered('agri_animals_left')[:1]
        if not line:
            raise UserError(self.env._("Every animal received on this order is registered already."))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Create Animals"),
            'res_model': 'agriculture.animal.create',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id, 'default_purchase_line_id': line.id},
        }

    def action_view_agri_animals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Animals"),
            'res_model': 'agriculture.animal',
            'view_mode': 'list,form',
            'domain': [('purchase_line_id', 'in', self.order_line.ids)],
            'context': {'create': False, 'active_test': False},
        }


class AgricultureAnimalCreate(models.TransientModel):
    _name = 'agriculture.animal.create'
    _description = 'Create Animals from a Purchase Order'

    order_id = fields.Many2one('purchase.order', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='order_id.company_id')
    purchase_line_id = fields.Many2one(
        'purchase.order.line', string='Order Line', required=True, ondelete='cascade',
        domain="[('order_id', '=', order_id), ('product_id.agri_type', '=', 'livestock')]")
    left = fields.Integer(related='purchase_line_id.agri_animals_left', string='Animals to Register')
    flock_id = fields.Many2one(related='purchase_line_id.agri_flock_id', string='Batch')
    farm_id = fields.Many2one(
        'agriculture.farm', required=True, compute='_compute_from_line', store=True, readonly=False, precompute=True,
        domain="[('company_id', '=', company_id)]")
    species = fields.Selection(
        SPECIES, required=True, compute='_compute_from_line', store=True, readonly=False, precompute=True)
    breed_id = fields.Many2one(
        'agriculture.breed', compute='_compute_breed_id', store=True, readonly=False, precompute=True,
        domain="[('species', '=', species)]")
    quantity = fields.Integer(
        string='Number of Animals', required=True, compute='_compute_quantity', store=True, readonly=False,
        precompute=True)
    tag_prefix = fields.Char(
        string='Ear Tag Prefix', compute='_compute_tags', store=True, readonly=False, precompute=True)
    first_number = fields.Integer(compute='_compute_tags', store=True, readonly=False, precompute=True)
    line_ids = fields.One2many(
        'agriculture.animal.create.line', 'wizard_id', string='Animals', compute='_compute_line_ids', store=True,
        readonly=False)

    @api.depends('purchase_line_id')
    def _compute_from_line(self):
        for wizard in self:
            flock = wizard.purchase_line_id.agri_flock_id
            warehouse = wizard.order_id.sudo().picking_type_id.warehouse_id
            wizard.farm_id = flock.farm_id or self.env['agriculture.farm'].search(
                [('warehouse_id', 'in', warehouse.ids)], limit=1)
            wizard.species = flock.species

    @api.depends('purchase_line_id', 'species')
    def _compute_breed_id(self):
        for wizard in self:
            flock = wizard.purchase_line_id.agri_flock_id
            if flock and flock.species == wizard.species:
                wizard.breed_id = flock.breed_id
            elif wizard.breed_id.species != wizard.species:
                wizard.breed_id = False

    @api.depends('purchase_line_id')
    def _compute_quantity(self):
        for wizard in self:
            wizard.quantity = wizard.purchase_line_id.agri_animals_left

    @api.depends('order_id')
    def _compute_tags(self):
        for wizard in self:
            wizard.tag_prefix = f"{wizard.order_id.name}-" if wizard.order_id else ''
            wizard.first_number = wizard.order_id.agri_animal_count + 1

    @api.depends('quantity', 'tag_prefix', 'first_number')
    def _compute_line_ids(self):
        for wizard in self:
            count = max(min(wizard.quantity, wizard.left), 0)
            wizard.line_ids = [Command.clear()] + [
                Command.create({'ear_tag': f"{wizard.tag_prefix or ''}{wizard.first_number + index:03d}"})
                for index in range(count)]

    def action_create_animals(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("Add at least one animal."))
        if len(self.line_ids) > self.left:
            raise UserError(self.env._(
                "Only %s animals of this order line are received and not registered yet.", self.left))
        flock = self.flock_id
        animals = self.env['agriculture.animal'].create([{
            'ear_tag': line.ear_tag,
            'sex': line.sex,
            'birth_date': line.birth_date,
            'farm_id': self.farm_id.id,
            'flock_id': flock.id,
            'species': self.species,
            'breed_id': self.breed_id.id,
            'purpose_ids': [Command.set(flock.purpose_ids.ids)],
            'purchase_line_id': self.purchase_line_id.id,
        } for line in self.line_ids])
        action = self.order_id.action_view_agri_animals()
        if len(animals) == 1:
            action.update(view_mode='form', res_id=animals.id)
        return action


class AgricultureAnimalCreateLine(models.TransientModel):
    _name = 'agriculture.animal.create.line'
    _description = 'Animal to Create'

    wizard_id = fields.Many2one('agriculture.animal.create', required=True, ondelete='cascade')
    ear_tag = fields.Char(required=True)
    sex = fields.Selection([('female', 'Female'), ('male', 'Male')])
    birth_date = fields.Date()
