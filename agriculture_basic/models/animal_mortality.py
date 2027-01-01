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

from .livestock_trade import LIVESTOCK, _line_qty


class AgricultureHelper(models.AbstractModel):
    _inherit = 'agriculture.helper'

    @api.model
    def take_dead_animals(self, product, qty, warehouses, origin, label, account=None, ear_tag=None):
        """Take up to `qty` animals out of these warehouses, never more than they hold.
        No cost is charged: the purchase bill already did that."""
        moves = self.env['stock.move']
        for warehouse in warehouses:
            quants = self.env['stock.quant'].search([
                ('product_id', '=', product.id), ('quantity', '>', 0),
                ('location_id', 'child_of', warehouse.lot_stock_id.id)])
            # an animal with its own serial number is taken by that number
            for quant in quants.sorted(lambda q: not (ear_tag and q.lot_id.name == ear_tag)):
                part = min(qty, quant.quantity)
                if part <= 0:
                    return moves
                moves |= self._stock_move(
                    product, part, quant.location_id, self.consumption_location(warehouse.company_id), origin, label,
                    lot=quant.lot_id, company=warehouse.company_id,
                    extra={'agri_analytic_account_id': account.id if account else False})
                qty -= part
        return moves


class AgricultureFlockMortality(models.Model):
    _inherit = 'agriculture.flock.mortality'

    animal_id = fields.Many2one('agriculture.animal', readonly=True, copy=False, index=True)
    move_ids = fields.Many2many('stock.move', copy=False)
    # False on deaths entered before this existed: editing those must not change the stock
    updates_stock = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.sudo().updates_stock = True
        records._take_from_stock()
        return records

    def write(self, vals):
        if not {'quantity', 'flock_id'} & vals.keys():
            return super().write(vals)
        if any(record.animal_id for record in self):
            raise UserError(self.env._("This death belongs to an animal. Use Set Active on the animal to undo it."))
        self._return_to_stock()
        result = super().write(vals)
        self._take_from_stock()
        return result

    def unlink(self):
        self._return_to_stock()
        self.animal_id.filtered(lambda animal: animal.state == 'dead').state = 'active'
        return super().unlink()

    def _take_from_stock(self):
        # sudo: farm users have no inventory or purchase rights
        for record in self.sudo().filtered('updates_stock'):
            flock, animal, left = record.flock_id, record.animal_id, record.quantity
            for product, bought in record._stock_products():
                moves = self.env['agriculture.helper'].sudo().take_dead_animals(
                    product, min(left, bought), flock.farm_id.warehouse_id, flock.name,
                    self.env._("Mortality: %s", animal.ear_tag or flock.name),
                    account=flock.analytic_account_id, ear_tag=animal.ear_tag)
                record.move_ids |= moves
                left -= sum(moves.mapped('quantity'))

    def _stock_products(self):
        """[(product, how many of the batch are still in stock)], for the animals that were bought."""
        self.ensure_one()
        flock, animal = self.flock_id, self.animal_id
        if animal.purchase_line_id:
            return [(animal.purchase_line_id.product_id, 1)]
        if animal and (flock.initial_count or flock.receipt_ids):
            return []  # not from a purchase order: it was never in stock
        result = []
        for product in flock.purchase_line_ids.product_id.filtered(lambda p: p.agri_type == LIVESTOCK):
            bought = sum(_line_qty(line, line.qty_received)
                         for line in flock.purchase_line_ids if line.product_id == product)
            sold = sum(_line_qty(line, line.qty_delivered)
                       for line in flock.sale_line_ids if line.product_id == product)
            dead = sum(flock.mortality_ids.move_ids.filtered(lambda m: m.product_id == product).mapped('quantity'))
            result.append((product, max(bought - sold - dead, 0)))
        return result

    def _return_to_stock(self):
        for record in self.sudo().filtered('move_ids'):
            self.env['agriculture.helper'].sudo().unconsume(
                record.move_ids, self.env._("Mortality undone: %s", record.flock_id.name))
            record.move_ids = [Command.clear()]


class AgricultureAnimal(models.Model):
    _inherit = 'agriculture.animal'

    mortality_ids = fields.One2many('agriculture.flock.mortality', 'animal_id', readonly=True)
    death_move_ids = fields.Many2many('stock.move', copy=False, readonly=True)

    def action_mark_dead(self):
        animals = self.filtered(lambda animal: animal.state != 'dead')
        result = super(AgricultureAnimal, animals).action_mark_dead()
        for animal in animals:
            flock = animal.flock_id
            if flock.state == 'running' and flock.current_count > 0:
                self.env['agriculture.flock.mortality'].create(
                    {'flock_id': flock.id, 'quantity': 1, 'animal_id': animal.id})
                continue
            # no running batch to count it on: only the stock changes
            line = animal.sudo().purchase_line_id
            if line:
                warehouses = animal.sudo().farm_id.warehouse_id | line.order_id.picking_type_id.warehouse_id
                animal.sudo().death_move_ids = self.env['agriculture.helper'].sudo().take_dead_animals(
                    line.product_id, 1, warehouses, animal.ear_tag, self.env._("Mortality: %s", animal.ear_tag),
                    ear_tag=animal.ear_tag)
        return result

    def action_set_active(self):
        if (any(animal.state == 'dead' for animal in self)
                and not self.env.user.has_group('agriculture_basic.group_agri_manager')):
            raise UserError(self.env._("Only a Farm Manager can reverse a death."))
        result = super().action_set_active()
        for animal in self.sudo():
            animal.mortality_ids.unlink()
            if animal.death_move_ids:
                self.env['agriculture.helper'].sudo().unconsume(
                    animal.death_move_ids, self.env._("Mortality undone: %s", animal.ear_tag))
                animal.death_move_ids = [Command.clear()]
        return result
