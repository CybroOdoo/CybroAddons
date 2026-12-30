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
from odoo import fields, models
from odoo.exceptions import UserError

from ..models.dispatch_tools import internal_write


class PharmaShipmentSplit(models.TransientModel):
    """Move deliveries of a shipment onto a new one, e.g. those not packed in
    time, or the cold-chain ones for a refrigerated vehicle."""
    _name = 'pharma.shipment.split'
    _description = 'Split Shipment'

    shipment_id = fields.Many2one(
        comodel_name='pharma.shipment', required=True, readonly=True, ondelete='cascade')
    line_ids = fields.One2many(
        comodel_name='pharma.shipment.split.line', inverse_name='wizard_id', string='Deliveries')

    def action_split(self):
        """Move the ticked deliveries to a new draft shipment."""
        self.ensure_one()
        shipment = self.shipment_id
        shipment._check_dispatch_user()
        shipment.check_access('write')
        if shipment.state not in ('draft', 'ready'):
            raise UserError(self.env._('Only a shipment not yet dispatched can be split.'))
        moving = self.line_ids.filtered('move').delivery_id
        if moving - shipment.delivery_ids:
            raise UserError(self.env._('Only deliveries of %s can be moved.', shipment.name))
        if not moving:
            raise UserError(self.env._('Tick the deliveries that go on the new shipment.'))
        if moving == shipment.delivery_ids:
            raise UserError(self.env._(
                'Leave at least one delivery on %s: moving everything is not a split.',
                shipment.name))
        with internal_write():
            new_shipment = shipment.create({
                'partner_id': shipment.partner_id.id,
                'company_id': shipment.company_id.id,
                'scheduled_date': shipment.scheduled_date,
                'expected_delivery_date': shipment.expected_delivery_date,
                'checklist_template_id': shipment.checklist_template_id.id,
                'transport_reason': shipment.transport_reason,
                'transport_mode': shipment.transport_mode,
                'transporter_id': shipment.transporter_id.id,
                'split_from_id': shipment.id,
            })
            moving.sudo().write({'shipment_id': new_shipment.id})
            moving.line_ids.sudo().write({'shipment_id': new_shipment.id})
        shipment.message_post(body=self.env._(
            'Split: %(pickings)s moved to shipment %(new)s.',
            pickings=', '.join(moving.picking_id.mapped('name')), new=new_shipment.name))
        new_shipment.message_post(body=self.env._('Split from shipment %s.', shipment.name))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.shipment',
            'res_id': new_shipment.id,
            'view_mode': 'form',
            'target': 'current',
        }


class PharmaShipmentSplitLine(models.TransientModel):
    """One delivery of the shipment, ticked when it moves to the new one."""
    _name = 'pharma.shipment.split.line'
    _description = 'Split Shipment Delivery'

    wizard_id = fields.Many2one(
        comodel_name='pharma.shipment.split', required=True, ondelete='cascade')
    delivery_id = fields.Many2one(
        comodel_name='pharma.shipment.delivery', required=True, ondelete='cascade')
    picking_id = fields.Many2one(related='delivery_id.picking_id', string='Delivery Order')
    storage_class_id = fields.Many2one(related='delivery_id.storage_class_id')
    is_packed = fields.Boolean(related='delivery_id.is_packed')
    package_count = fields.Integer(related='delivery_id.package_count')
    move = fields.Boolean(string='Move to New Shipment')
