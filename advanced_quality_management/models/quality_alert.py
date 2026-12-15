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
from odoo import models, fields, api
from odoo.exceptions import UserError


class QualityAlert(models.Model):
    _name = 'quality.alert'
    _description = 'Quality Control Alert'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New',
                       help='Unique reference sequence generated for the quality alert.')
    check_id = fields.Many2one('quality.check', string='Quality Check', readonly=True,
                               help='Reference to the failed quality check that triggered this alert.')
    product_id = fields.Many2one('product.product', required=True,
                                 help='Product linked to the alert.')
    quantity = fields.Float(default=1.0,
                            help='The quantity of defective products affected by this alert.')
    team_id = fields.Many2one('quality.team', string='Quality Team', required=True,
                              help='The quality team responsible for resolving this alert.')
    user_id = fields.Many2one('res.users', string='Responsible', tracking=True,
                              help='The user assigned to investigate and resolve this quality alert.')

    state = fields.Selection([
        ('new', 'New'),
        ('assigned', 'Assigned'),
        ('action_taken', 'Action Taken'),
        ('resolved', 'Resolved'),
        ('closed', 'Closed')
    ], default='new', required=True, tracking=True,
        help='The current lifecycle status of the quality alert.')

    priority = fields.Selection([
        ('0', 'Low'),
        ('1', 'Medium'),
        ('2', 'High'),
        ('3', 'Critical')
    ], default='0', tracking=True,
        help='The urgency or severity level of the quality alert.')

    root_cause = fields.Selection([
        ('supplier', 'Supplier Issue'),
        ('manufacturing', 'Manufacturing Defect'),
        ('packaging', 'Packaging Damage'),
        ('other', 'Other')
    ], required=True, default='other', tracking=True,
        help='The primary source or reason for the quality failure.')

    resolution = fields.Text(string='Resolution Details', tracking=True, help='Corrective actions details.')
    active = fields.Boolean(default=True,
                            help='Archive/unarchive flag to hide/show the alert record.')

    action_type = fields.Selection([
        ('return', 'Return product to vendor'),
        ('damaged', 'Move product to damaged stock'),
        ('rework', 'Rework/Repair product'),
        ('replace', 'Replace with a new product'),
        ('accept', 'Accept with deviation'),
        ('scrap', 'Scrap product')
    ], string='Action Taken', tracking=True,
        help='The final corrective action chosen and executed to resolve the quality alert.')
    completion_date = fields.Date(tracking=True,
                                  help='The date on which the corrective action was confirmed and completed.')

    @api.model_create_multi
    def create(self, vals_list):
        """
        Creates new quality.alert records, automatically generating a sequence code
        for the name and creating associated external failure costs if triggered
        by a customer return quality check.
        """
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('quality.alert.seq') or 'New'
        records = super().create(vals_list)
        for record in records:
            picking = record.check_id.picking_id if record.check_id else False
            if picking and picking.picking_type_id.code == 'incoming' and picking.location_id.usage == 'customer':
                vendor = picking.partner_id
                if not vendor:
                    if record.product_id.seller_ids:
                        vendor = record.product_id.seller_ids[0].partner_id
                    elif record.product_id.product_tmpl_id.seller_ids:
                        vendor = record.product_id.product_tmpl_id.seller_ids[0].partner_id

                self.env['quality.cost.external.failure'].create({
                    'complaint_ref': self.env._("Quality Alert: %s", record.name),
                    'product_id': record.product_id.id,
                    'refund_amount': 0.0,
                    'replacement_cost': 0.0,
                    'support_cost': 0.0,
                    'vendor_id': vendor.id if vendor else False,
                    'date': fields.Date.today(),
                    'alert_id': record.id,
                    'picking_id': picking.id,
                })
        return records

    def write(self, vals):
        """
        Overrides the standard write method to prevent modifications to quality alerts
        that are already in the 'closed' state.
        """
        for alert in self:
            if alert.state == 'closed':
                raise UserError(self.env._("Closed alerts cannot be edited."))
        return super().write(vals)

    def action_assign(self):
        """Assign the current user to the quality alert."""

        for alert in self:
            vals = {'state': 'assigned'}
            if not alert.user_id:
                vals['user_id'] = self.env.user.id
            alert.write(vals)

    def action_take_action(self):
        """Open the wizard to record the corrective action taken for the alert."""
        self.ensure_one()
        return {
            'name': self.env._('Take Corrective Action'),
            'type': 'ir.actions.act_window',
            'res_model': 'quality.alert.action.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_alert_id': self.id,
                'default_user_id': self.user_id.id or self.env.user.id,
            }
        }

    def action_resolve(self):
        """Mark the corrective action of the alert as taken."""
        self.write({'state': 'resolved'})

    def action_close(self):
        """Close the alert once a resolution has been entered."""
        for alert in self:
            if not alert.resolution or not alert.resolution.strip():
                raise UserError(self.env._("Every alert must contain resolution details before closing."))
            alert.write({'state': 'closed'})
            alert.message_post(body=self.env._("Quality Alert closed. Resolution Details: %s", alert.resolution))
            if alert.check_id:
                alert.check_id.message_post(
                    body=self.env._("Related Quality Alert %(alert)s has been closed. Resolution Details: "
                                    "%(resolution)s",
                                    alert=alert.name,
                                    resolution=alert.resolution))
            if alert.team_id:
                alert.team_id.message_post(
                    body=self.env._("Quality Alert '%(alert)s' for product '%(product)s' has been closed. "
                                    "Resolution: %(resolution)s",
                                    alert=alert.name,
                                    product=alert.product_id.display_name,
                                    resolution=alert.resolution)
                )

            alert.activity_ids.action_done()
