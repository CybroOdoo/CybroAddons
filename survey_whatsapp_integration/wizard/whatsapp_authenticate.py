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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class WhatsappAuthenticate(models.TransientModel):
    """Create a new model for WhatsApp Authentication"""
    _name = 'whatsapp.authenticate'
    _description = 'WhatsApp Authentication Wizard'

    qrcode = fields.Binary(attachment=False, string="QR Code",
                           help="QR code for scanning")
    configuration_manager_id = fields.Many2one(
        "configuration.manager",
        help="Configuration manager details")

    @api.constrains('configuration_manager_id')
    def _check_active(self):
        """Mark the configuration as verified once the QR code is scanned,
        and block saving while WhatsApp is not connected."""
        for wizard in self:
            config = wizard.configuration_manager_id
            headers = {
                "client-id": config.instance,
                "token": config.token,
            }
            req = requests.get("https://api.apichat.io/v1/status",
                               headers=headers, timeout=10)
            if not req.json().get('is_connected'):
                raise ValidationError(self.env._(
                    "WhatsApp is not connected yet. Please scan the QR code "
                    "with WhatsApp on your phone, then save again."))
            config.state = "verified"
