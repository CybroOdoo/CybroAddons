# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

import requests
from odoo import fields, models
from odoo.exceptions import ValidationError


class ConfigurationManager(models.Model):
    """Create new model for WhatsApp Configuration Manager"""
    _name = "configuration.manager"
    _description = "Configuration Manager"
    _rec_name = 'instance'

    instance = fields.Char(required=True,
                           help="Instance ID of your APIChat account")
    token = fields.Char(required=True,
                        help="Token of your APIChat account")
    state = fields.Selection(
        selection=[('draft', 'Draft'),
                   ('verified', 'Verified')],
        default='draft',
        help="State of the WhatsApp connection")

    def action_authenticate(self):
        """ Opens a wizard for scanning QR code,
        After scanning number get active status."""
        url = "https://api.apichat.io/v1/status"
        headers = {
            "client-id": self.instance,
            "token": self.token,
            "Accept-Encoding": "identity"
        }
        req = requests.get(url, headers=headers, timeout=10)
        if req.status_code != 200:
            raise ValidationError(self.env._("Please provide a valid token"))
        if req.text == 'Client not found.':
            return self.display_notification(
                'danger', self.env._('Please check the field values'))
        if 'qr' in req.json().keys():
            self.state = "draft"
            new_data = req.json()['qr'].replace('data:image/png;base64,', '')
            return self.open_authenticate_wizard(new_data)
        if req.json()['is_connected']:
            self.state = "verified"
            return self.display_notification(
                'success', self.env._('Already connected'))

    def display_notification(self, message_type, message):
        """ Got connected message"""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': message,
                'type': message_type,
                'sticky': False,
            }
        }

    def open_authenticate_wizard(self, qrcode):
        """Opens QR code scanning wizard"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'whatsapp.authenticate',
            'name': self.env._('WhatsApp Connect'),
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_qrcode': qrcode,
                'default_configuration_manager_id': self.id,
            }
        }
