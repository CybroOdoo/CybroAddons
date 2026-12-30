# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions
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
from odoo import api, fields, models


class IrAttachment(models.Model):
    """
    Inherits from 'ir.attachment' to manage document expiry dates
    and handle automated expiry notifications for owners and customers.
    """
    _inherit = 'ir.attachment'

    expiry_date = fields.Date(string='Expiry Date',
                              help="For setting expiry date for the document")
    expiry_notification = fields.Boolean(string='Expiry Date Notification',
                                         help="For sending expiry notification")
    partner_id = fields.Many2one('res.partner', string="Partner",
                                 help="For adding the partner ")
    document_email_to = fields.Char(
        default=lambda self: self.env['ir.config_parameter'].sudo().get_str(
            'advanced_project_management_system.email') or False, string="Email to",
        help="For getting owner email")
    document_mai_customer = fields.Boolean(
        default=lambda self: self.env['ir.config_parameter'].sudo().get_bool(
            'advanced_project_management_system.notify_customer'), string="Email to customer",
        help="Notify email to customer ")

    # ---------------------------------------------------------
    # Onchange methods
    # ---------------------------------------------------------

    @api.onchange('res_id')
    def _onchange_res_id(self):
        """
        Automatically links the related project's customer to the attachment
        when the resource ID is updated.
        """
        attachments = self.search([('res_model', '=', 'project.project')])
        for attachment in attachments:
            projects = self.env['project.project'].search(
                [('id', '=', attachment.res_id)])
            if projects.partner_id:
                attachment.partner_id = projects.partner_id.id

    # ---------------------------------------------------------
    # Action methods
    # ---------------------------------------------------------

    def document_expire_notification(self):
        """
        Scans attachments for upcoming or past expiry dates and sends
        email notifications to customers and internal owners accordingly.
        """
        if self.env['ir.config_parameter'].sudo().get_bool(
                'advanced_project_management_system.notify_customer'):
            attachments = self.search([('expiry_date', '!=', None)])
            for attachment in attachments:
                if attachment.expiry_date < fields.Date.today():
                    mail_template = attachment.env.ref(
                        'advanced_project_management_system.document_expire_notification_to_customer')
                    mail_template.send_mail(attachment.id, force_send=True)
        attachments = self.search([('expiry_date', '!=', None)])
        for attachment in attachments:
            if attachment.expiry_notification:
                if attachment.expiry_date < fields.Date.today():
                    mail_template = attachment.env.ref(
                        'advanced_project_management_system.document_expire_notification_mail_template')
                    mail_template.send_mail(attachment.id, force_send=True)
