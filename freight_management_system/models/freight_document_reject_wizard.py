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


class FreightDocumentRejectWizard(models.TransientModel):
    """Wizard to capture a mandatory reason when rejecting a customer document."""

    _name = 'freight.document.reject.wizard'
    _description = "Reject Customer Document"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade')
    kind = fields.Selection([
        ('ci', "Commercial Invoice"),
        ('pl', "Packing List"),
        ('ti', "Tax Invoice / Delivery Challan"),
        ('ew', "E-way Bill"),
        ('ei', "E-invoice (IRN / QR)"),
        ('lr', "Lorry Receipt / Consignment Note"),
        ('dgd', "Safety Data Sheet (SDS)"),
    ], string="Document", required=True)
    reason = fields.Text(string="Why is this document not verified?", required=True)

    def action_confirm(self):
        """Record the rejection reason on the shipment and close the wizard."""
        self.ensure_one()
        self.env['stock.picking'].freight_console_customer_doc_verify(
            self.picking_id.id, self.kind, False, self.reason)
        return {'type': 'ir.actions.act_window_close'}
