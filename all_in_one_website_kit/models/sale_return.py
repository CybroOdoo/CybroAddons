# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo import  api, fields, models


class SaleReturn(models.Model):
    """Class for model sale return to view all related datas"""
    _name = 'sale.return'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    _rec_name = "name"
    _order = "name"
    _description = "Return Order"

    @api.model
    def _get_default_name(self):
        """Returns the default name to the sale return"""
        return self.env['ir.sequence'].next_by_code('sale.return')

    active = fields.Boolean(default=True,
                            help="Enable the field to active the record")
    name = fields.Char(default=lambda self: self._get_default_name(),
                       help="The field returns the sequence number of "
                            "sales return.")
    product_id = fields.Many2one('product.product', string="Product Variant",
                                 required=True,
                                 help="Defines the product variant that need to"
                                      " be returned")
    product_tmpl_id = fields.Many2one('product.template',
                                      related="product_id.product_tmpl_id",
                                      store=True, string="Product",
                                      help="Defines the product")
    order_id = fields.Many2one('sale.order', string="Sale Order", required=True,
                               help="The field refer the sale order ")
    partner_id = fields.Many2one('res.partner', string="Customer",
                                 help="The field refer the partner")
    user_id = fields.Many2one('res.users', string="Responsible",
                              default=lambda self: self.env.user,
                              help="The field refer the user.")
    create_date = fields.Datetime(help="The field shows the create date.")
    quantity = fields.Float(default=0,
                            help='The field refer the quantity')
    received_qty = fields.Float(string="Received Quantity",
                                help="The field refer the received quantity")
    reason = fields.Text(help="The field defines reason for the sale return")
    stock_picking_ids = fields.One2many('stock.picking',
                                        'return_order_pick_id',
                                        domain="[('return_order_id','=',False)]",
                                        string="Return Picking",
                                        help="Shows the return picking of the "
                                             "corresponding return order")
    picking_count = fields.Integer(compute="_compute_delivery_picking_count",
                                   string='Picking Order', copy=False,
                                   default=0, store=True,
                                   help="Field compute the count of picking")
    delivery_count = fields.Integer(compute="_compute_delivery_picking_count",
                                    string='Delivery Order', copy=False,
                                    default=0, store=True,
                                    help="Field compute the count of delivery")
    state = fields.Selection(
        [('draft', 'Draft'), ('confirm', 'Confirm'), ('done', 'Done'),
         ('cancel', 'Canceled')], string='Status', readonly=True,
        default='draft', help="Defines the state of sales return")
    source_pick_ids = fields.One2many('stock.picking',
                                      'return_order_id',
                                      string="Source Delivery",
                                      domain="[('return_order_pick_id','=',False)]",
                                      help="Shows the delivery orders of the "
                                           "corresponding return order")
    note = fields.Text(help="The field can add the note")
    to_refund = fields.Boolean(string='Update SO/PO Quantity',
                               help='Trigger a decrease of the delivered/'
                                    'received quantity in'
                                    ' the associated Sale Order/Purchase Order')

    def return_confirm(self):
        """Confirm the sale return and create the stock return picking."""
        if not self.source_pick_ids:
            stock_picks = self.env['stock.picking'].search([
                ('origin', '=', self.order_id.name),
            ])
            moves = stock_picks.mapped('move_ids').filtered(
                lambda move: move.product_id == self.product_id
            )
        else:
            moves = self.source_pick_ids.mapped('move_ids').filtered(
                lambda move: move.product_id == self.product_id
            )

        if not moves:
            return False

        # Use the move with the largest ordered quantity.
        move = moves.sorted(
            key=lambda m: m.product_uom_qty,
            reverse=True,
        )[0]

        picking = move.picking_id

        # Get the return picking type.
        return_picking_type = picking.picking_type_id.return_picking_type_id

        if not return_picking_type:
            return False

        # Create the return picking.
        return_picking = self.env['stock.picking'].create({
            'picking_type_id': return_picking_type.id,
            'location_id': picking.location_dest_id.id,
            'location_dest_id': picking.location_id.id,
            'origin': 'Return of %s' % picking.name,
        })

        # Create the return stock move.
        return_move = self.env['stock.move'].create({
            'product_id': move.product_id.id,
            'product_uom_qty': self.quantity,
            'picking_id': return_picking.id,
            'location_id': picking.location_dest_id.id,
            'location_dest_id': picking.location_id.id,
            'origin_returned_move_id': move.id,
        })

        # Preserve the refund flag if the field exists.
        if 'to_refund' in return_move._fields:
            return_move.to_refund = self.to_refund

        # Confirm the return picking.
        return_picking.action_confirm()

        # Reserve stock where possible.
        return_picking.action_assign()

        # Add custom return information.
        return_picking.write({
            'note': self.reason,
            'return_order_id': False,
            'return_order_pick_id': self.id,
            'return_order_picking': True,
        })

        self.write({
            'state': 'confirm',
        })

        return return_picking

    def return_cancel(self):
        """Cancel the return"""
        self.write({'state': 'cancel'})
        if self.stock_picking_ids:
            for rec in self.stock_picking_ids.filtered(
                    lambda s: s.state not in ['done', 'cancel']):
                rec.action_cancel()

    def _get_report_base_filename(self):
        """
        Passing the record name as report name
        :return:
        """
        self.ensure_one()
        return 'Sale Return - %s' % (self.name)

    def _compute_access_url(self):
        """
         For computing the access url for each sale order
        """
        res = super()._compute_access_url()
        for order in self:
            order.access_url = '/my/return_orders/%s' % order.id
        return res

    @api.depends('stock_picking_ids', 'state')
    def _compute_delivery_picking_count(self):
        """Function to compute picking and delivery counts"""
        for rec in self:
            rec.delivery_count = 0
            rec.picking_count = 0
            if rec.source_pick_ids:
                rec.delivery_count = len(rec.source_pick_ids)
            else:
                rec.delivery_count = self.env['stock.picking'].search_count(
                    [('return_order_id', 'in', self.ids),
                     ('return_order_picking', '=', False)])
            if rec.stock_picking_ids:
                rec.picking_count = len(rec.stock_picking_ids)
            else:
                rec.picking_count = self.env['stock.picking'].search_count(
                    [('return_order_pick_id', 'in', self.ids),
                     ('return_order_picking', '=', True)])

    def action_view_picking(self):
        """Function to view the stock picking transfers"""
        action = self.env["ir.actions.actions"]._for_xml_id(
            "stock.action_picking_tree_all")
        pickings = self.mapped('stock_picking_ids')
        if not self.stock_picking_ids:
            pickings = self.env['stock.picking'].search(
                [('return_order_pick_id', '=', self.id),
                 ('return_order_picking', '=', True)])
        if len(pickings) > 1:
            action['domain'] = [('id', 'in', pickings.ids)]
        elif pickings:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            action['views'] = form_view + [
                (state, view) for state, view in action.get('views', [])
                if view != 'form']
            action['res_id'] = pickings.id
        # Prepare the context.
        picking_id = pickings.filtered(
            lambda pick: pick.picking_type_id.code == 'outgoing')[:1] \
            or pickings[:1]
        action['context'] = dict(
            self.env.context,
            default_partner_id=self.partner_id.id,
            default_picking_type_id=picking_id.picking_type_id.id)
        return action

    def action_view_delivery(self):
        """Function to view the delivery transfers"""
        action = self.env["ir.actions.actions"]._for_xml_id(
            "stock.action_picking_tree_all")
        pickings = self.mapped('source_pick_ids')
        if not self.source_pick_ids:
            pickings = self.env['stock.picking'].search(
                [('return_order_id', '=', self.id),
                 ('return_order_picking', '=', False)])
        if len(pickings) > 1:
            action['domain'] = [('id', 'in', pickings.ids)]
        elif pickings:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            action['views'] = form_view + [
                (state, view) for state, view in action.get('views', [])
                if view != 'form']
            action['res_id'] = pickings.id
        # Prepare the context.
        picking_id = pickings.filtered(
            lambda pick: pick.picking_type_id.code == 'outgoing')[:1] \
            or pickings[:1]
        action['context'] = dict(
            self.env.context,
            default_partner_id=self.partner_id.id,
            default_picking_type_id=picking_id.picking_type_id.id)
        return action

    @api.onchange('order_id', 'source_pick_ids')
    def _onchange_sale_order(self):
        """All the fields are updated according to the sale order"""
        delivery = None
        if self.order_id:
            self.partner_id = self.order_id.partner_id
            delivery = self.env['stock.picking'].search(
                [('origin', '=', self.order_id.name)])
        if self.source_pick_ids:
            delivery = self.source_pick_ids
        if delivery:
            product_ids = delivery.move_ids.mapped(
                'product_id').ids
            delivery = delivery.ids
        else:
            product_ids = self.order_id.order_line.mapped('product_id').ids
        return {'domain': {'source_pick_ids': [('id', 'in', delivery)],
                           'product_id': [('id', 'in', product_ids)]}}

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Method to  onchange product id"""
        if self.product_id and self.source_pick_ids:
            moves = self.source_pick_ids.mapped(
                'move_ids').filtered(
                lambda p: p.product_id == self.product_id)
            if moves:
                self.received_qty = sum(moves.mapped('quantity'))
