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
from odoo import _, fields, models
from odoo.exceptions import UserError

MANAGER_GROUP = 'stock.group_stock_manager'


class FreightPrepayOverrideWizard(models.TransientModel):
    """A manager lets the cargo leave before the customer's payment is registered, and says why."""

    _name = 'freight.prepay.override.wizard'
    _description = "Dispatch Without Payment"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade')
    blocker = fields.Char(related='picking_id.freight_prepayment_message', string="What is outstanding")
    reason = fields.Text(string="Reason", required=True,
                         help="Why the cargo may leave before the payment is registered. It is kept on the shipment.")

    def action_confirm(self):
        """Record the manager's permission to dispatch without payment, with the reason."""
        self.ensure_one()
        reason = (self.reason or '').strip()
        if len(reason) < 5:
            raise UserError(_("Give the reason for dispatching without the payment."))
        self.picking_id.freight_prepay_override_apply(reason)
        return {'type': 'ir.actions.act_window_close'}
