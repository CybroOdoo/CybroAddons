# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
from urllib.parse import quote

from odoo import _, fields, models
from odoo.exceptions import UserError


class WhatsappSendMessage(models.TransientModel):
    """This model is used for sending WhatsApp messages through Odoo."""
    _name = 'whatsapp.send.message'
    _description = "Whatsapp Wizard"

    user_id = fields.Many2one('res.partner', string="Recipient",
                              required=True,
                              help="Select the contact to whom the "
                                   "WhatsApp message will be sent.")
    mobile = fields.Char(related='user_id.phone', readonly=False,
                         required=True,
                         help="Phone number of the selected recipient. "
                              "This number will be used to send "
                              "the WhatsApp message.")
    message = fields.Text(string="Message", required=True,
                          help="Enter the message content you "
                               "want to send via WhatsApp.")

    def action_send_message(self):
        """This method is called to send the WhatsApp message using the
         provided details."""
        self.ensure_one()
        if not self.mobile or not self.mobile.strip():
            raise UserError(_("Please provide a valid phone number for the recipient."))
        if not self.message or not self.message.strip():
            raise UserError(_("Please enter a message to send."))

        phone = quote(self.mobile.strip(), safe='+')
        encoded_message = quote(self.message)
        return {
            'type': 'ir.actions.act_url',
            'url': f"https://api.whatsapp.com/send?phone={phone}&text={encoded_message}",
            'target': 'new',
        }
