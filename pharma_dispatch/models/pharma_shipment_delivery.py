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
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

from .dispatch_tools import internal_write, is_internal_write
from .stock_storage_category import format_range


class PharmaShipmentDelivery(models.Model):
    """One delivery order on a shipment, with its packages and loggers.

    A delivery holds the products of one temperature class, so the shipment
    shows one line per delivery instead of every product line. The batches
    are kept as shipment lines for the delivery challan and the proof of
    delivery.
    """
    _name = 'pharma.shipment.delivery'
    _description = 'Shipment Delivery'
    _order = 'shipment_id, sequence, id'

    sequence = fields.Integer(default=10)
    shipment_id = fields.Many2one(
        comodel_name='pharma.shipment', required=True, index=True, ondelete='cascade')
    picking_id = fields.Many2one(
        comodel_name='stock.picking', string='Delivery Order', required=True,
        index=True, ondelete='restrict',
        domain="[('picking_type_code', '=', 'outgoing'), ('pharma_is_packed', '=', True),"
               " ('pharma_shipment_id', '=', False)]")
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    state = fields.Selection(related='shipment_id.state', store=True)
    partner_id = fields.Many2one(related='picking_id.partner_id', string='Delivery Address')
    origin = fields.Char(related='picking_id.origin', string='Source Document')
    reference_ids = fields.Many2many(related='picking_id.reference_ids', string='References')
    picking_state = fields.Selection(related='picking_id.state', string='Delivery Status')
    storage_class_id = fields.Many2one(
        related='picking_id.pharma_storage_class_id', string='Temperature Class', store=True)
    temp_min = fields.Float(related='storage_class_id.pharma_temp_min', string='Min (°C)')
    temp_max = fields.Float(related='storage_class_id.pharma_temp_max', string='Max (°C)')
    range_display = fields.Char(related='storage_class_id.pharma_range_display', string='Range')
    is_cold_chain = fields.Boolean(
        related='storage_class_id.pharma_cold_chain', string='Cold Chain', store=True)
    is_packed = fields.Boolean(related='picking_id.pharma_is_packed', string='Packed')
    package_ids = fields.Many2many(
        comodel_name='stock.package', compute='_compute_packages', string='Packages')
    package_count = fields.Integer(compute='_compute_packages', string='Packages #')
    cold_box_ids = fields.Many2many(
        comodel_name='stock.package', compute='_compute_packages', string='Cold Boxes')
    logger_ids = fields.Many2many(
        comodel_name='maintenance.equipment', relation='pharma_shipment_delivery_logger_rel',
        column1='delivery_id', column2='equipment_id', string='Loggers',
        domain="[('category_id.is_temperature_logger', '=', True)]",
        help='Loggers travelling in the cold boxes of this delivery. Their readings '
             'are checked against the range of the delivery\'s temperature class.')
    line_ids = fields.One2many(
        comodel_name='pharma.shipment.line', inverse_name='delivery_id', string='Batches')
    temperature_ids = fields.One2many(
        comodel_name='pharma.shipment.temperature', inverse_name='delivery_id',
        string='Readings')
    arrival_damaged = fields.Boolean(
        string='Affected', copy=False,
        help='The delivery did not arrive intact (shipment answered No to "Arrived '
             'Intact?"). Only the ticked deliveries are recorded as damaged.')
    arrival_reason = fields.Char(string='Reason', copy=False)
    shipped_qty = fields.Float(
        string='Shipped', compute='_compute_arrival_qty', digits='Product Unit',
        help='Quantity of the delivery order loaded on the shipment.')
    damaged_qty = fields.Float(
        string='Damaged', compute='_compute_arrival_qty', inverse='_inverse_damaged_qty',
        digits='Product Unit', readonly=False,
        help='Quantity of this delivery that arrived damaged. It is booked on the '
             'batches of the delivery order, earliest expiry first, and comes back '
             'on the draft return.')
    received_qty = fields.Float(
        string='Received', compute='_compute_arrival_qty', digits='Product Unit',
        help='Shipped quantity less the damaged quantity.')
    return_picking_id = fields.Many2one(
        comodel_name='stock.picking', string='Return', readonly=True, copy=False,
        help='Draft return of the damaged quantity, made when the shipment is '
             'marked as delivered.')
    arrived_intact = fields.Boolean(
        compute='_compute_arrived_intact', store=True,
        help='Every delivery arrives intact unless the shipment answered No and '
             'this delivery was ticked.')

    ARRIVAL_FIELDS = {'arrival_damaged', 'arrival_reason', 'damaged_qty'}

    @api.depends('picking_id.move_line_ids.result_package_id',
                 'picking_id.move_line_ids.result_package_id.package_type_id.is_cold_box')
    def _compute_packages(self):
        for delivery in self:
            packages = delivery.picking_id.move_line_ids.filtered('quantity').result_package_id
            delivery.package_ids = packages
            delivery.package_count = len(packages)
            delivery.cold_box_ids = packages.filtered('package_type_id.is_cold_box')

    @api.depends('line_ids.quantity', 'line_ids.damaged_qty')
    def _compute_arrival_qty(self):
        for delivery in self:
            delivery.shipped_qty = sum(delivery.line_ids.mapped('quantity'))
            delivery.damaged_qty = sum(delivery.line_ids.mapped('damaged_qty'))
            delivery.received_qty = max(delivery.shipped_qty - delivery.damaged_qty, 0.0)

    def _inverse_damaged_qty(self):
        """Book the damaged quantity on the batches of the delivery order,
        earliest expiry first."""
        rounding = self.env['decimal.precision'].precision_get('Product Unit')
        for delivery in self:
            if delivery.damaged_qty < 0:
                raise ValidationError(self.env._('The damaged quantity cannot be negative.'))
            if float_compare(delivery.damaged_qty, sum(delivery.line_ids.mapped('quantity')),
                             precision_digits=rounding) > 0:
                raise ValidationError(self.env._(
                    'The damaged quantity of %s is more than was shipped.',
                    delivery.picking_id.display_name))
            left = delivery.damaged_qty
            for line in delivery.line_ids.sorted(
                    lambda row: (row.expiration_date or date.max, row.id)):
                qty = min(left, line.quantity)
                left -= qty
                if float_compare(line.damaged_qty, qty, precision_digits=rounding):
                    line.damaged_qty = qty

    def _create_damage_return(self):
        """A draft return of the damaged quantity, per batch, from the
        customer back to the warehouse (the Returns Quarantine when the returns
        module routes it there)."""
        self.ensure_one()
        damaged = self.line_ids.filtered(lambda row: row.damaged_qty > 0)
        picking = self.picking_id
        if not damaged or self.return_picking_id or picking.state != 'done':
            return self.env['stock.picking']
        picking = picking.sudo().with_company(self.company_id)
        returned = picking._create_return()
        by_move = {}
        for line in damaged:
            by_move.setdefault(line.move_line_id.move_id, []).append(line)
        Line = self.env['stock.move.line'].sudo()
        for move in returned.move_ids:
            lines = by_move.get(move.origin_returned_move_id)
            if not lines:
                move.unlink()
                continue
            move.product_uom_qty = sum(
                row.uom_id._compute_quantity(row.damaged_qty, move.uom_id) for row in lines)
            # The batch of the delivery order, so the return comes back as it left.
            Line.create([{
                'move_id': move.id,
                'picking_id': returned.id,
                'product_id': move.product_id.id,
                'uom_id': move.uom_id.id,
                'lot_id': row.lot_id.id,
                'quantity': row.uom_id._compute_quantity(row.damaged_qty, move.uom_id),
                'location_id': returned.location_id.id,
                'location_dest_id': returned.location_dest_id.id,
            } for row in lines])
        if 'pharma_return_type' in returned._fields:
            # Returns & Recall installed: its deviation and credit note follow.
            returned.write({'pharma_return_type': 'damaged',
                            'pharma_return_reason': self.arrival_reason})
        returned.message_post(body=self.env._(
            'Damaged on arrival (shipment %(shipment)s): %(reason)s',
            shipment=self.shipment_id._get_html_link(), reason=self.arrival_reason or ''))
        with internal_write():
            self.write({'return_picking_id': returned.id})
        return returned

    @api.depends('shipment_id.arrived_intact', 'arrival_damaged')
    def _compute_arrived_intact(self):
        for delivery in self:
            delivery.arrived_intact = not (
                delivery.shipment_id.arrived_intact == 'no' and delivery.arrival_damaged)

    @api.depends('picking_id.display_name', 'range_display')
    def _compute_display_name(self):
        for delivery in self:
            name = delivery.picking_id.display_name or ''
            if delivery.storage_class_id:
                name = '%s – %s %s' % (name, delivery.storage_class_id.name, delivery.range_display)
            delivery.display_name = name

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('picking_id', 'shipment_id')
    def _check_picking(self):
        """A delivery order to the shipment's address, on one live shipment only."""
        for delivery in self:
            picking = delivery.picking_id
            if picking.picking_type_code != 'outgoing':
                raise ValidationError(self.env._('Only delivery orders can go on a shipment.'))
            if picking.partner_id != delivery.shipment_id.partner_id:
                raise ValidationError(self.env._(
                    'Delivery %(picking)s goes to %(address)s, but shipment %(shipment)s '
                    'goes to %(own)s: a shipment serves one customer address.',
                    picking=picking.name,
                    address=picking.partner_id.display_name or '-',
                    shipment=delivery.shipment_id.name,
                    own=delivery.shipment_id.partner_id.display_name))
            other = self.search([
                ('picking_id', '=', picking.id), ('id', '!=', delivery.id),
                ('state', '!=', 'cancel')], limit=1)
            if other:
                raise ValidationError(self.env._(
                    'Delivery %(picking)s is already on shipment %(shipment)s.',
                    picking=picking.name, shipment=other.shipment_id.name))

    @api.constrains('logger_ids', 'shipment_id')
    def _check_loggers(self):
        """Loggers go with cold-chain deliveries only, one delivery each."""
        for delivery in self.filtered('logger_ids'):
            if not delivery.is_cold_chain:
                raise ValidationError(self.env._(
                    '%s is not a cold-chain delivery: it travels without a temperature logger.',
                    delivery.picking_id.name))
            shared = delivery.shipment_id.delivery_ids.filtered(
                lambda d: d != delivery and d.logger_ids & delivery.logger_ids)
            if shared:
                raise ValidationError(self.env._(
                    'Logger %(logger)s cannot monitor two deliveries (%(a)s, %(b)s): '
                    'give each delivery its own logger.',
                    logger=', '.join((shared.logger_ids & delivery.logger_ids).mapped('name')),
                    a=delivery.picking_id.name, b=shared[0].picking_id.name))

    # ------------------------------------------------------------------
    # ORM: the delivery list changes only while the shipment is a draft
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Only a draft shipment takes deliveries; their lines load at once."""
        deliveries = super().create(vals_list)
        deliveries.shipment_id._check_deliveries_editable()
        deliveries._sync_lines()
        return deliveries

    def write(self, vals):
        """Arrival condition only while on the road, loggers only before dispatch;
        a changed delivery reloads its lines."""
        if self.ARRIVAL_FIELDS & set(vals) and not (self.env.su or is_internal_write()):
            closed = self.shipment_id.filtered(
                lambda s: s.state not in ('dispatched', 'in_transit', 'on_hold'))
            if closed:
                raise UserError(self.env._(
                    'The condition on arrival of %s is entered while the goods are on '
                    'the road, before the shipment is closed.',
                    ', '.join(closed.mapped('name'))))
        if {'picking_id', 'shipment_id'} & set(vals):
            self.shipment_id._check_deliveries_editable()
        if 'logger_ids' in vals:
            locked = self.shipment_id.filtered(lambda s: s.state not in ('draft', 'ready'))
            if locked:
                raise UserError(self.env._(
                    'The loggers of shipment %s were fixed when it was dispatched.',
                    ', '.join(locked.mapped('name'))))
        if vals.get('arrival_damaged') is False and 'damaged_qty' not in vals:
            # Unticked: the delivery arrived intact after all.
            vals = dict(vals, damaged_qty=0.0)
        res = super().write(vals)
        if {'picking_id', 'shipment_id'} & set(vals):
            self.shipment_id._check_deliveries_editable()
            self._sync_lines()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self.shipment_id._check_deliveries_editable()

    def unlink(self):
        """Remove the delivery together with its shipment lines."""
        with internal_write():
            self.line_ids.sudo().unlink()
        return super().unlink()

    def _sync_lines(self):
        """The batches follow the delivery order: one line per packed move line."""
        Line = self.env['pharma.shipment.line'].sudo()
        for delivery in self.sudo():
            move_lines = delivery.picking_id.move_line_ids.filtered(lambda ml: ml.quantity > 0)
            stale = delivery.line_ids.filtered(lambda row: row.move_line_id not in move_lines)
            missing = move_lines - delivery.line_ids.move_line_id
            if not (stale or missing):
                continue
            with internal_write():
                Line.browse(stale.ids).unlink()
                Line.create([{
                    'shipment_id': delivery.shipment_id.id,
                    'delivery_id': delivery.id,
                    'move_line_id': move_line.id,
                } for move_line in missing])

    def _pharma_range_label(self):
        self.ensure_one()
        return format_range(self.temp_min, self.temp_max) if self.storage_class_id else ''
