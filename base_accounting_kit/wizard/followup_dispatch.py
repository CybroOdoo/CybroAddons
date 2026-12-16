# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FollowupDispatch(models.TransientModel):
    """Send dialog of a follow-up: the due step's email, recipients and
    files, editable before sending."""
    _name = 'followup.dispatch'
    _description = 'Send Follow-up'

    partner_id = fields.Many2one('res.partner', string="Customer", required=True, readonly=True)
    step_id = fields.Many2one('followup.line', string="Level", readonly=True)
    send_email = fields.Boolean(related='step_id.send_email')
    print_letter = fields.Boolean(related='step_id.print_letter')
    creates_task = fields.Boolean(related='step_id.creates_task')
    recipient_ids = fields.Many2many('res.partner', string="To",
                                     help="Contacts who receive the email.")
    subject = fields.Char()
    body = fields.Html(sanitize_style=True)
    attachment_ids = fields.Many2many('ir.attachment', string="Attachments")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        partner = self.env['res.partner'].browse(values.get('partner_id'))
        if not partner:
            return values
        step = partner._get_next_followup_line()
        if not step:
            raise UserError(_("No follow-up level is due for %s.", partner.name))
        values['step_id'] = step.id
        if step.send_email:
            email = partner._followup_email(step)
            # pending files of a composer, moved to the customer when sent
            attachments = self.env['ir.attachment'].create([{
                'name': name, 'raw': content, 'res_model': 'mail.compose.message', 'res_id': 0,
            } for name, content in partner._followup_files(step)])
            values.update({
                'recipient_ids': [fields.Command.set(partner._followup_recipients().ids)],
                'subject': email.get('subject'),
                'body': email.get('body'),
                'attachment_ids': [fields.Command.set(attachments.ids)],
            })
        return values

    def action_send(self):
        self.ensure_one()
        email = None
        if self.send_email:
            missing = self.recipient_ids.filtered(lambda partner: not partner.email)
            if not self.recipient_ids or missing:
                raise UserError(_("Add an email address to %s, or print the letter instead.",
                                  ', '.join(missing.mapped('name')) or self.partner_id.name))
            email = {
                'partner_ids': self.recipient_ids.ids, 'subject': self.subject,
                'body': self.body, 'attachment_ids': self.attachment_ids.ids,
            }
        self.partner_id._send_followup(self.step_id, email=email)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _("Follow-up '%s' sent.", self.step_id.name),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_print_letter(self):
        self.ensure_one()
        return self.partner_id.action_print_followup_letter()
