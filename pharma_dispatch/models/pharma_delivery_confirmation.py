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
from odoo import api, fields, models


class PharmaDeliveryConfirmation(models.Model):
    """Proof of delivery (PoD) of a customer delivery order, created read-only
    when its shipment is marked delivered."""
    _name = 'pharma.delivery.confirmation'
    _description = 'Pharma Delivery Confirmation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'delivery_date desc, id desc'

    name = fields.Char(
        string='Confirmation Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Unique sequence identifier for the delivery confirmation.',
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery Order',
        required=True,
        index=True,
        ondelete='restrict',
        help='Outgoing transfer / delivery order being confirmed.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        related='picking_id.partner_id',
        string='Customer',
        store=True,
        readonly=True,
        index=True,
        help='Customer receiving the delivery.',
    )
    delivery_date = fields.Datetime(
        string='Actual Delivery Date & Time',
        default=fields.Datetime.now,
        required=True,
        tracking=True,
        help='Timestamp when the shipment was physically handed over to the customer.',
    )
    receiver_name = fields.Char(
        required=True,
        tracking=True,
        help='Name of the authorized hospital / pharmacy receiving agent.',
    )
    receiver_signature = fields.Binary(
        attachment=True,
        help='Customer receiver digital signature verifying receipt of goods.',
    )
    attachment_ids = fields.Many2many(
        comodel_name='ir.attachment',
        string='Proof of Delivery Documents',
        help='Scanned physical delivery notes, gate passes, or receipts.',
    )
    line_ids = fields.One2many(
        comodel_name='pharma.delivery.confirmation.line',
        inverse_name='confirmation_id',
        string='Delivered Items',
        copy=True,
        help='Individual products and batches included in this delivery.',
    )
    shipment_id = fields.Many2one(
        comodel_name='pharma.shipment',
        readonly=True,
        index=True,
        ondelete='restrict',
        help='Shipment that delivered this order.',
    )
    arrived_intact = fields.Selection(
        selection=[('yes', 'Yes'), ('no', 'No')],
        string='Arrived Intact?',
        default='yes',
        readonly=True,
        tracking=True,
        help='Whether the delivery arrived intact.',
    )
    arrival_reason = fields.Text(
        string='Damage / Intactness Reason',
        readonly=True,
        help='Reason recorded when the delivery did not arrive intact.',
    )
    receipt_note = fields.Text(
        string='Condition on Arrival',
        readonly=True,
        help='Arrival condition remarks from the shipment proof of delivery.',
    )
    confirmed_by_id = fields.Many2one(
        comodel_name='res.users',
        string='Marked Delivered By',
        readonly=True,
        help='User who marked the shipment as delivered.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company responsible for this delivery confirmation.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequential delivery confirmation reference number."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('pharma.delivery.confirmation') or 'New'
                )
        return super().create(vals_list)

    def action_view_picking(self):
        """Open the delivery order picking."""
        self.ensure_one()
        if not self.picking_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Delivery Order'),
            'res_model': 'stock.picking',
            'res_id': self.picking_id.id,
            'view_mode': 'form',
        }


class PharmaDeliveryConfirmationLine(models.Model):
    """Product and batch delivered on a delivery confirmation."""
    _name = 'pharma.delivery.confirmation.line'
    _description = 'Pharma Delivery Confirmation Line'

    confirmation_id = fields.Many2one(
        comodel_name='pharma.delivery.confirmation',
        string='Delivery Confirmation',
        required=True,
        index=True,
        ondelete='cascade',
        help='Parent delivery confirmation record.',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        required=True,
        ondelete='restrict',
        help='Pharmaceutical product delivered.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        ondelete='restrict',
        help='Specific batch or lot number of the delivered product.',
    )
    shipped_qty = fields.Float(
        string='Shipped Quantity',
        digits='Product Unit',
        required=True,
        default=0.0,
        help='Total quantity dispatched according to the delivery order.',
    )
    accepted_qty = fields.Float(
        string='Accepted Quantity',
        digits='Product Unit',
        default=0.0,
        help='Quantity accepted in good condition by the customer.',
    )
