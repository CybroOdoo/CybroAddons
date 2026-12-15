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


class QualityAlertActionWizard(models.TransientModel):
    _name = 'quality.alert.action.wizard'
    _description = 'Quality Alert Action Wizard'

    alert_id = fields.Many2one('quality.alert', string='Quality Alert', required=True, readonly=True,
                               help='The quality alert that this action is being taken for.')

    action_type = fields.Selection([
        ('return', 'Return product to vendor'),
        ('damaged', 'Move product to damaged stock'),
        ('rework', 'Rework/Repair product'),
        ('replace', 'Replace with a new product'),
        ('accept', 'Accept with deviation'),
        ('scrap', 'Scrap product')
    ], string='Action to Take', required=True, default='rework',
        help='Select the type of corrective action to perform (e.g., return to vendor, scrap, repair).')
    user_id = fields.Many2one('res.users', string='Responsible User', required=True,
                              help='The user responsible for carrying out and verifying this corrective action.')
    completion_date = fields.Date(required=True, default=fields.Date.context_today,
                                  help='The date when this corrective action is officially completed.')

    @api.model
    def default_get(self, fields_list):
        """
        Sets the default values for the wizard, automatically fetching the active
        quality alert and its responsible user from the context.
        """
        res = super(QualityAlertActionWizard, self).default_get(fields_list)
        active_id = self.env.context.get('active_id')
        if active_id and self.env.context.get('active_model') == 'quality.alert':
            alert = self.env['quality.alert'].browse(active_id)
            res.update({
                'alert_id': alert.id,
                'user_id': alert.user_id.id or self.env.user.id,
            })
        return res

    def action_confirm(self):
        """
        Confirms the corrective action taken for the quality alert, records the status,
        logs a message in the chatter, and sends email notifications to vendors or
        managers depending on whether the product is purchased or manufactured.
        """
        self.ensure_one()
        action_labels = dict(self._fields['action_type'].selection)
        selected_action_label = action_labels.get(self.action_type)

        self.alert_id.write({
            'state': 'action_taken',
            'action_type': self.action_type,
            'user_id': self.user_id.id,
            'completion_date': self.completion_date,
        })
        # Log the action in the chatter
        log_message = self.env._("Quality Alert Action Taken:<br/>"
                                 "<b>Action:</b> %(action)s<br/>"
                                 "<b>Responsible User:</b> %(user)s<br/>"
                                 "<b>Completion Date:</b> %(date)s",
                                 action=selected_action_label,
                                 user=self.user_id.name,
                                 date=self.completion_date)
        self.alert_id.message_post(body=log_message)
        # If there is a linked quality check, log it there too
        if self.alert_id.check_id:
            self.alert_id.check_id.message_post(
                body=self.env._("Related Quality Alert %(alert)s action confirmed: %(action)s",
                                alert=self.alert_id.name,
                                action=selected_action_label)
            )

        # Send email notification based on the product origin (Purchased vs Manufactured),
        # queued through the mail templates.
        alert = self.alert_id
        check = alert.check_id
        # 1. Purchased product (Quality alert linked to a purchase receipt picking)
        if check.picking_id.partner_id:
            template = self.env.ref('advanced_quality_management.mail_template_alert_action_vendor',
                                    raise_if_not_found=False)
            if template and check.picking_id.partner_id.email:
                template.with_context(action_label=selected_action_label).send_mail(alert.id)

        # 2. Manufactured product (Quality alert linked to a Manufacturing Order):
        #    notify the team leader, the responsible user and the administrator.
        elif check.production_id:
            admin_user = self.env.ref('base.user_admin', raise_if_not_found=False)
            users = alert.team_id.user_id | alert.user_id | (admin_user or self.env['res.users'])
            recipient_emails = list(dict.fromkeys(user.email_formatted for user in users if user.email))
            template = self.env.ref('advanced_quality_management.mail_template_alert_action_internal',
                                    raise_if_not_found=False)
            if template and recipient_emails:
                template.with_context(action_label=selected_action_label).send_mail(
                    alert.id, email_values={'email_to': ','.join(recipient_emails)})

        return {'type': 'ir.actions.act_window_close'}
