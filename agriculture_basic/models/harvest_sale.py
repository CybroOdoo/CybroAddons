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
from odoo.exceptions import UserError, ValidationError

from .livestock_trade import _line_qty


class AgricultureHarvestLine(models.Model):
    _inherit = 'agriculture.harvest.line'

    sale_line_ids = fields.One2many('sale.order.line', 'agri_harvest_line_id', readonly=True)
    ordered_qty = fields.Float(
        string='On Sales Orders', compute='_compute_ordered_qty', compute_sudo=True, digits='Product Unit',
        help='On quotations and sales orders that are not cancelled.')
    left_qty = fields.Float(
        string='Left to Sell', compute='_compute_ordered_qty', compute_sudo=True, digits='Product Unit')

    @api.depends('harvest_id.name', 'grade_id.name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.harvest_id.name} - {line.grade_id.name}"

    @api.depends('qty', 'state', 'grade_id.is_waste', 'sale_line_ids.product_uom_qty', 'sale_line_ids.product_uom_id',
                 'sale_line_ids.state')
    def _compute_ordered_qty(self):
        for line in self:
            line.ordered_qty = line._get_ordered_qty(('draft', 'sent', 'sale'))
            saleable = line.qty if line.state == 'done' and not line.grade_id.is_waste else 0.0
            line.left_qty = max(saleable - line.ordered_qty, 0.0)

    def _get_ordered_qty(self, states):
        self.ensure_one()
        return sum(_line_qty(sale, sale.product_uom_qty) for sale in self.sale_line_ids if sale.state in states)


class AgricultureHarvest(models.Model):
    _inherit = 'agriculture.harvest'

    left_qty = fields.Float(string='Left to Sell', compute='_compute_left_qty', digits='Product Unit')
    can_sell = fields.Boolean(compute='_compute_left_qty')
    sale_order_count = fields.Integer(compute='_compute_sale_order_count')

    @api.depends('line_ids.left_qty')
    @api.depends_context('uid')
    def _compute_left_qty(self):
        may_sell = (self.env.user.has_group('sales_team.group_sale_salesman')
                    and self.env.user.has_group('agriculture_basic.group_feature_sale'))
        for harvest in self:
            harvest.left_qty = sum(harvest.line_ids.mapped('left_qty'))
            harvest.can_sell = may_sell and harvest.left_qty > 0

    @api.depends('line_ids.sale_line_ids')
    def _compute_sale_order_count(self):
        for harvest in self:
            harvest.sale_order_count = len(harvest.sudo().line_ids.sale_line_ids.order_id)

    def action_create_sale_order(self):
        """Open a new quotation filled with what is left to sell; it is saved once the customer is chosen."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: line.left_qty > 0)
        if not lines:
            raise UserError(self.env._("Nothing is left to sell of harvest %s.", self.name))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Quotation"),
            'res_model': 'sale.order',
            'view_mode': 'form',
            'context': {
                'default_company_id': self.company_id.id,
                'default_origin': self.name,
                'default_warehouse_id': self.farm_id.sudo().warehouse_id.id,
                'default_order_line': [Command.create({
                    'product_id': self.product_id.id,
                    'product_uom_id': self.uom_id.id,
                    'product_uom_qty': line.left_qty,
                    'agri_harvest_line_id': line.id,
                }) for line in lines],
            },
        }

    def action_view_sales(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Sales Orders"),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('order_line.agri_harvest_line_id', 'in', self.line_ids.ids)],
            'context': {'create': False},
        }


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    sale_order_count = fields.Integer(compute='_compute_sale_order_count')

    @api.depends('harvest_ids.line_ids.sale_line_ids')
    def _compute_sale_order_count(self):
        for cycle in self:
            cycle.sale_order_count = len(cycle.sudo().harvest_ids.line_ids.sale_line_ids.order_id)

    def action_view_sales(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Sales Orders"),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('order_line.agri_harvest_line_id', 'in', self.harvest_ids.line_ids.ids)],
            'context': {'create': False},
        }


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    agri_harvest_line_id = fields.Many2one(
        'agriculture.harvest.line', string='Harvest', index='btree_not_null',
        domain="[('state', '=', 'done'), ('grade_id.is_waste', '=', False), ('company_id', '=', company_id), "
               "('harvest_id.product_id', '=', product_id)]",
        help='The harvest this line sells. The revenue goes to its crop cycle.')

    @api.depends('agri_harvest_line_id')
    def _compute_analytic_distribution(self):
        res = super()._compute_analytic_distribution()
        for line in self:
            # sudo: a salesperson may have no agriculture rights
            account = line.sudo().agri_harvest_line_id.cycle_id.analytic_account_id
            if account:
                line.analytic_distribution = {str(account.id): 100.0}
        return res

    @api.constrains('agri_harvest_line_id', 'product_id', 'product_uom_id', 'product_uom_qty')
    def _check_agri_harvest(self):
        for line in self.sudo().filtered('agri_harvest_line_id'):
            harvest_line = line.agri_harvest_line_id
            if line.product_id != harvest_line.harvest_id.product_id:
                raise ValidationError(self.env._(
                    "Harvest %(harvest)s is %(produce)s, not %(product)s.", harvest=harvest_line.harvest_id.name,
                    produce=harvest_line.harvest_id.product_id.display_name, product=line.product_id.display_name))
            if harvest_line.state != 'done' or harvest_line.grade_id.is_waste:
                raise ValidationError(self.env._("%s cannot be sold.", harvest_line.display_name))
        self.filtered(lambda line: line.state == 'sale')._check_agri_harvest_quantity()

    def _check_agri_harvest_quantity(self):
        """What is on confirmed orders, these lines included, cannot be more than what was harvested."""
        lines = self.sudo()
        for harvest_line in lines.agri_harvest_line_id:
            uom = harvest_line.uom_id
            confirmed = lines.filtered(lambda line: line.agri_harvest_line_id == harvest_line)
            confirmed |= harvest_line.sale_line_ids.filtered(lambda line: line.state == 'sale')
            ordered = sum(_line_qty(line, line.product_uom_qty) for line in confirmed)
            if uom.compare(ordered, harvest_line.qty) > 0:
                others = sum(_line_qty(line, line.product_uom_qty) for line in confirmed - lines)
                raise ValidationError(self.env._(
                    "Only %(left)g %(unit)s of %(harvest)s is left to sell.",
                    left=max(harvest_line.qty - others, 0.0), unit=uom.name, harvest=harvest_line.display_name))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        for order in self.filtered(lambda order: order.state in ('draft', 'sent')):
            order._agri_prepare_harvests()
        return super().action_confirm()

    def _agri_prepare_harvests(self):
        self.ensure_one()
        lines = self.order_line.filtered(lambda line: line.sudo().agri_harvest_line_id)
        if not lines:
            return
        lines._check_agri_harvest_quantity()
        # the produce is delivered from the farm that harvested it
        farms = self.sudo().order_line.agri_harvest_line_id.farm_id | self.sudo().order_line.agri_flock_id.farm_id
        if len(farms.warehouse_id) != 1:
            raise UserError(self.env._("Sell the harvests of one farm on each order."))
        self.warehouse_id = farms.warehouse_id


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _update_reserved_quantity_vals(self, need, location_id, lot_id=None, package_id=None, owner_id=None,
                                       strict=True):
        """Deliver the lot of the harvest that was sold, not the oldest one."""
        lot_id = lot_id or self.sudo().sale_line_id.agri_harvest_line_id.lot_id
        return super()._update_reserved_quantity_vals(need, location_id, lot_id, package_id, owner_id, strict)
