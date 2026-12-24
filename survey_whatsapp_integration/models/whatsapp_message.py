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

from odoo import fields, models


class WhatsappMessage(models.Model):
    """Create new model for WhatsApp Message"""
    _name = "whatsapp.message"
    _description = "WhatsApp Message"
    _rec_name = 'to_user'

    status = fields.Char(help="Status of WhatsApp messages")
    from_user = fields.Many2one('res.users', string="Sent From",
                                help="User who sent the WhatsApp message",
                                required=True)
    to_user = fields.Char(string="Sent To",
                          help="WhatsApp number the message was sent to",
                          required=True)
    body = fields.Text(string="Message",
                       help="Message body of the WhatsApp message",
                       required=True)
