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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class ApprovalManagementDecision(models.TransientModel):
    _name = 'approval.management.decision'
    _description = 'Decision on an Approval Request'

    # a plain number: a many2one would show the name of any request to people who may not read it
    request_id = fields.Integer(required=True)
    awaited_text = fields.Char(compute='_compute_awaited_text')
    decision = fields.Selection([('approved', "Approve"), ('rejected', "Reject")], required=True, default='rejected')
    for_others = fields.Boolean()
    reason = fields.Text(required=True)

    @api.depends('request_id')
    def _compute_awaited_text(self):
        for wizard in self:
            request = wizard._get_request()
            request.check_access('read')
            wizard.awaited_text = request.awaited_text

    def _get_request(self):
        self.ensure_one()
        return self.env['approval.management.request'].browse(self.request_id).exists()

    def action_confirm(self):
        """Pass the decision on; the request checks who is asking."""
        self.ensure_one()
        request = self._get_request()
        return request._get_notification(request._decide(self.decision, self.reason, self.for_others))
