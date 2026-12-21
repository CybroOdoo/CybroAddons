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


class FreightBookOverrideWizard(models.TransientModel):
    """A manager lets the carrier be booked before the customer accepted the quotation, and says why."""

    _name = 'freight.book.override.wizard'
    _description = "Book Before Customer Acceptance"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade')
    reason = fields.Text(string="Reason", required=True,
                         help="Why the carrier is booked before the customer accepts. It is kept on the shipment.")

    def action_confirm(self):
        """Record the manager's permission to book before the acceptance, with the reason."""
        self.ensure_one()
        reason = (self.reason or '').strip()
        if len(reason) < 5:
            raise UserError(_("Give the reason for booking the carrier before the customer accepts."))
        self.picking_id.freight_book_override_apply(reason)
        return {'type': 'ir.actions.act_window_close'}
