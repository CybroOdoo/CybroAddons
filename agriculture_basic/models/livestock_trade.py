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

LIVESTOCK = 'livestock'


def _line_qty(line, qty):
    """``qty`` of an order line, expressed in the product's unit."""
    uom = line.product_uom_id if 'product_uom_id' in line._fields else line.uom_id
    return uom._compute_quantity(qty, line.product_id.uom_id) if uom else qty


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    agri_type = fields.Selection(
        selection_add=[(LIVESTOCK, 'Live Animal / Bird')], ondelete={LIVESTOCK: 'set null'})


class AgricultureFlock(models.Model):
    _inherit = 'agriculture.flock'

    purchase_line_ids = fields.One2many('purchase.order.line', 'agri_flock_id', readonly=True)
    sale_line_ids = fields.One2many('sale.order.line', 'agri_flock_id', readonly=True)
    purchased_qty = fields.Integer(string='Purchased', compute='_compute_counts')
    sold_qty = fields.Integer(string='Sold', compute='_compute_counts')
    purchase_order_count = fields.Integer(compute='_compute_order_counts')
    sale_order_count = fields.Integer(compute='_compute_order_counts')

    @api.depends('purchase_line_ids.qty_received', 'sale_line_ids.qty_delivered')
    def _compute_counts(self):
        res = super()._compute_counts()
        for flock in self:
            # sudo: farm users see the headcount without having Sales or Purchase rights
            trade = flock.sudo()
            flock.purchased_qty = round(sum(
                _line_qty(line, line.qty_received) for line in trade.purchase_line_ids
                if line.product_id.agri_type == LIVESTOCK))
            flock.sold_qty = round(sum(
                _line_qty(line, line.qty_delivered) for line in trade.sale_line_ids
                if line.product_id.agri_type == LIVESTOCK))
            flock.received_qty += flock.purchased_qty
            total = flock.initial_count + flock.received_qty
            flock.current_count = total - flock.mortality_qty - flock.sold_qty
            flock.mortality_rate = 100.0 * flock.mortality_qty / total if total else 0.0
        return res

    def _compute_order_counts(self):
        for flock in self:
            trade = flock.sudo()
            flock.purchase_order_count = len(trade.purchase_line_ids.order_id)
            flock.sale_order_count = len(trade.sale_line_ids.order_id)

    def _action_view_orders(self, model, orders):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env[model]._description,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': [('id', 'in', orders.ids)],
        }

    def action_view_purchases(self):
        self.ensure_one()
        return self._action_view_orders('purchase.order', self.purchase_line_ids.order_id)

    def action_view_sales(self):
        self.ensure_one()
        return self._action_view_orders('sale.order', self.sale_line_ids.order_id)

    def _get_farm_warehouse(self):
        """The single warehouse of these batches' farms; an order can only use one."""
        warehouse = self.farm_id.warehouse_id
        if len(warehouse) != 1:
            raise UserError(self.env._("Use batches of one farm with a warehouse on each order."))
        return warehouse


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    agri_flock_id = fields.Many2one(
        'agriculture.flock', string='Livestock Batch', copy=False, index='btree_not_null',
        domain="[('state', '!=', 'closed'), ('company_id', '=', company_id)]",
        help='The animals received are added to this batch. Leave it empty to buy animals without a batch.')

    @api.depends('agri_flock_id.analytic_account_id')
    def _compute_analytic_distribution(self):
        res = super()._compute_analytic_distribution()
        for line in self:
            account = line.sudo().agri_flock_id.analytic_account_id
            if account:
                line.analytic_distribution = {str(account.id): 100.0}
        return res


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def button_confirm(self):
        for order in self.filtered(lambda o: o.state in ('draft', 'sent')):
            order._agri_prepare_batches()
        return super().button_confirm()

    def _agri_prepare_batches(self):
        self.ensure_one()
        # a line without a batch is allowed: its animals can be registered one by one after they arrive
        flocks = self.order_line.filtered(lambda line: not line.display_type).sudo().agri_flock_id
        if not flocks:
            return
        if any(f.state == 'closed' or f.company_id != self.company_id for f in flocks):
            raise UserError(self.env._("Choose open batches of company %s.", self.company_id.name))
        flocks.action_start()
        # the animals are received into the farm, not the company's main warehouse
        self.picking_type_id = flocks._get_farm_warehouse().in_type_id


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    agri_flock_id = fields.Many2one(
        'agriculture.flock', string='Livestock Batch', copy=False, index='btree_not_null',
        domain="[('state', '!=', 'draft'), ('company_id', '=', company_id)]")

    @api.depends('agri_flock_id.analytic_account_id')
    def _compute_analytic_distribution(self):
        res = super()._compute_analytic_distribution()
        for line in self:
            # the invoice line copies this, which posts the revenue on the batch
            account = line.sudo().agri_flock_id.analytic_account_id
            if account:
                line.analytic_distribution = {str(account.id): 100.0}
        return res


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        for order in self.filtered(lambda o: o.state in ('draft', 'sent')):
            order._agri_check_batches()
        return super().action_confirm()

    def _agri_check_batches(self):
        self.ensure_one()
        lines = self.order_line.filtered(lambda line: not line.display_type)
        if any(line.product_id.agri_type == LIVESTOCK and not line.agri_flock_id for line in lines):
            raise UserError(self.env._("Choose a Livestock Batch on every live animal line."))
        flocks = lines.sudo().agri_flock_id
        if not flocks:
            return
        if any(f.state == 'draft' or f.company_id != self.company_id for f in flocks):
            raise UserError(self.env._("Choose started batches of company %s.", self.company_id.name))
        self.warehouse_id = flocks._get_farm_warehouse()
        for flock in flocks:
            ordered = sum(
                _line_qty(line, line.product_uom_qty) for line in lines
                if line.sudo().agri_flock_id == flock and line.product_id.agri_type == LIVESTOCK)
            if not ordered:
                continue
            # already on confirmed orders but not delivered yet
            pending = sum(
                _line_qty(line, max(line.product_uom_qty - line.qty_delivered, 0.0))
                for line in flock.sale_line_ids
                if line.state == 'sale' and line.product_id.agri_type == LIVESTOCK)
            if ordered > flock.current_count - pending:
                raise UserError(self.env._(
                    "Batch %(batch)s has only %(count)s animals left to sell.",
                    batch=flock.name, count=max(int(flock.current_count - pending), 0)))
