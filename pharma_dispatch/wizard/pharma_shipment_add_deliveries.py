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
from odoo import fields, models
from odoo.exceptions import UserError


class PharmaShipmentAddDeliveries(models.TransientModel):
    """Add Deliveries: the customer's packed deliveries without a shipment
    (or alone on their own automatic shipment), all ticked by default."""
    _name = 'pharma.shipment.add.deliveries'
    _description = 'Add Deliveries to Shipment'

    shipment_id = fields.Many2one(
        comodel_name='pharma.shipment', required=True, readonly=True, ondelete='cascade')
    line_ids = fields.One2many(
        comodel_name='pharma.shipment.add.deliveries.line', inverse_name='wizard_id',
        string='Deliveries')

    def _load_candidates(self):
        self.ensure_one()
        shipment = self.shipment_id
        pickings = self.env['stock.picking'].search([
            ('picking_type_code', '=', 'outgoing'),
            ('company_id', '=', shipment.company_id.id),
            ('partner_id', '=', shipment.partner_id.id),
            ('pharma_selectable', '=', True),
            ('id', 'not in', shipment.delivery_ids.picking_id.ids),
            ('state', 'in', ('assigned', 'done')),
        ], order='scheduled_date, id')
        if not pickings:
            raise UserError(self.env._(
                '%s has no other packed delivery to add.', shipment.partner_id.display_name))
        self.line_ids = [fields.Command.create({'picking_id': p.id, 'add': True}) for p in pickings]

    def _open(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Add Deliveries'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_add(self):
        """Put the ticked deliveries on the shipment."""
        self.ensure_one()
        pickings = self.line_ids.filtered('add').picking_id
        if not pickings:
            raise UserError(self.env._('Tick the deliveries to add.'))
        self.shipment_id.check_access('write')
        self.shipment_id._add_pickings(pickings)
        return {'type': 'ir.actions.act_window_close'}


class PharmaShipmentAddDeliveriesLine(models.TransientModel):
    """A packed delivery of the customer that can be added to the shipment."""
    _name = 'pharma.shipment.add.deliveries.line'
    _description = 'Delivery to Add to a Shipment'

    wizard_id = fields.Many2one(
        comodel_name='pharma.shipment.add.deliveries', required=True, ondelete='cascade')
    picking_id = fields.Many2one(comodel_name='stock.picking', string='Delivery Order', required=True)
    partner_id = fields.Many2one(related='picking_id.partner_id', string='Customer')
    origin = fields.Char(related='picking_id.origin', string='Order')
    scheduled_date = fields.Datetime(related='picking_id.scheduled_date')
    storage_class_id = fields.Many2one(related='picking_id.pharma_storage_class_id')
    add = fields.Boolean(default=True)
