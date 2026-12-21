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
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .freight_docs_late import DELAY_REASONS


class FreightReplanWizard(models.TransientModel):
    """Choose a new pickup date (and documents due date) for a shipment that has not started moving."""

    _name = 'freight.replan.wizard'
    _description = "Re-plan Shipment Dates"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade')
    reason = fields.Selection(DELAY_REASONS, string="Reason", required=True, default='docs')
    note = fields.Text(string="Note")
    old_pickup_date = fields.Datetime(related='picking_id.scheduled_date', string="Current Pickup Date")
    old_eta = fields.Datetime(related='picking_id.freight_eta', string="Current ETA")
    old_docs_due_date = fields.Date(related='picking_id.freight_docs_due_date', string="Current Documents Due Date")
    new_pickup_date = fields.Datetime(string="New Pickup Date", required=True)
    new_docs_due_date = fields.Date(string="New Documents Due Date")
    ask_customer = fields.Boolean(
        string="Ask the customer to accept the new dates", default=True,
        help="The e-mail has a button where the customer accepts the new dates or asks to cancel.")
    docs_due_required = fields.Boolean(compute='_compute_docs_due_required')
    warning = fields.Text(compute='_compute_warning')

    @api.depends('picking_id.freight_docs_due_date', 'new_pickup_date')
    def _compute_docs_due_required(self):
        for wizard in self:
            old_due = wizard.picking_id.freight_docs_due_date
            wizard.docs_due_required = bool(
                old_due and wizard.new_pickup_date and old_due > wizard.new_pickup_date.date())

    @api.depends('picking_id', 'new_pickup_date')
    def _compute_warning(self):
        for wizard in self:
            wizard.warning = "\n".join(wizard.picking_id._freight_replan_warnings()) if wizard.picking_id else False

    def action_confirm(self):
        self.ensure_one()
        picking = self.picking_id
        picking._freight_check_can_replan()
        if self.new_pickup_date == picking.scheduled_date:
            raise UserError(_("Choose a pickup date that is different from the current one."))
        if self.docs_due_required and not self.new_docs_due_date:
            raise UserError(_("Choose a new date for the documents: the current one is after the new pickup date."))
        if self.new_docs_due_date and self.new_docs_due_date > self.new_pickup_date.date():
            raise UserError(_("The documents must arrive on or before the pickup date."))
        picking._freight_replan(self.new_pickup_date, self.new_docs_due_date, self.reason, (self.note or '').strip(),
                             ask_customer=self.ask_customer)
        return {'type': 'ir.actions.act_window_close'}
