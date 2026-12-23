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
from odoo import api, fields, models
from odoo.exceptions import UserError

from .dispatch_tools import internal_write, is_shipment_validation

# Move-line fields a loaded shipment depends on.
SHIPMENT_KEYS = ('quantity', 'result_package_id', 'lot_id', 'picking_id', 'product_id')


class StockMoveLine(models.Model):
    """Packed delivery lines drive the shipments: a draft shipment follows
    them, a loaded one blocks any change."""
    _inherit = 'stock.move.line'

    pharma_shipment_line_ids = fields.One2many(
        comodel_name='pharma.shipment.line',
        inverse_name='move_line_id',
        string='Shipment Lines',
    )

    def _pharma_loaded_shipments(self):
        """Live shipments past draft carrying these lines' deliveries."""
        return self.sudo().picking_id.pharma_shipment_id.filtered(
            lambda s: s.state not in ('draft', 'cancel'))

    @api.model_create_multi
    def create(self, vals_list):
        """No new reservation on a delivery loaded on a shipment; a draft
        shipment follows the delivery."""
        move_lines = super().create(vals_list)
        loaded = move_lines.filtered(lambda ml: ml.quantity)._pharma_loaded_shipments()
        if loaded:
            raise UserError(self.env._(
                'Delivery %(pickings)s is loaded on shipment %(shipments)s. Set the '
                'shipment back to draft before changing the reservation.',
                pickings=', '.join(loaded.delivery_ids.picking_id.filtered(
                    lambda p: p in move_lines.picking_id).mapped('name')),
                shipments=', '.join(loaded.mapped('name'))))
        move_lines.picking_id._pharma_delivery_changed()
        return move_lines

    def write(self, vals):
        """Reservation and packing of a loaded delivery are frozen; a draft
        shipment follows the delivery."""
        keys = [key for key in SHIPMENT_KEYS if key in vals]
        if not keys or is_shipment_validation():
            return super().write(vals)
        loaded_lines = self.filtered(lambda ml: ml._pharma_loaded_shipments())
        before = {ml: {key: ml[key] for key in keys} for ml in loaded_lines}
        pickings = self.picking_id
        res = super().write(vals)
        changed = self.browse([ml.id for ml, old in before.items()
                               if any(ml[key] != value for key, value in old.items())])
        if changed:
            shipments = changed.sudo().pharma_shipment_line_ids.shipment_id.filtered(
                lambda s: s.state not in ('draft', 'cancel')) or changed._pharma_loaded_shipments()
            raise UserError(self.env._(
                'These delivery lines are loaded on shipment %s. Set the shipment back '
                'to draft before changing the reservation or the packing.',
                ', '.join(shipments.mapped('name'))))
        (pickings | self.picking_id)._pharma_delivery_changed()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_pharma_shipment_lines(self):
        """Unreserving drops the line from a draft shipment, never from a loaded one."""
        shipment_lines = self.sudo().pharma_shipment_line_ids
        loaded = shipment_lines.shipment_id.filtered(lambda s: s.state not in ('draft', 'cancel'))
        # Dispatch validates the deliveries: core may drop lines not delivered.
        if loaded and not is_shipment_validation():
            raise UserError(self.env._(
                'These delivery lines are loaded on shipment %s. Set the shipment back '
                'to draft before changing the reservation.',
                ', '.join(loaded.mapped('name'))))
        with internal_write():
            shipment_lines.unlink()

    def unlink(self):
        """A draft shipment follows the delivery after an unreservation."""
        pickings = self.picking_id
        res = super().unlink()
        pickings.exists()._pharma_delivery_changed()
        return res
