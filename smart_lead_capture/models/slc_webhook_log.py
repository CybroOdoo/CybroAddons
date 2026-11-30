# -*- coding: utf-8 -*-
###############################################################################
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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import fields, models


class SlcWebhookLog(models.Model):
    """Audit trail of the requests received by the Google Form webhook."""
    _name = 'slc.webhook.log'
    _description = 'Smart Lead Capture Webhook Log'
    _order = 'id desc'

    name = fields.Char(string='Reference', required=True, readonly=True)
    status = fields.Selection(
        [('success', 'Success'), ('error', 'Error')],
        required=True, readonly=True)
    action = fields.Selection(
        [('created', 'Lead Created'),
         ('updated', 'Lead Updated'),
         ('none', 'No Action')],
        default='none', readonly=True)
    lead_id = fields.Many2one(
        'crm.lead', ondelete='set null', readonly=True)
    remote_ip = fields.Char(string='Remote IP', readonly=True)
    message = fields.Char(readonly=True)
    payload = fields.Text(readonly=True)
