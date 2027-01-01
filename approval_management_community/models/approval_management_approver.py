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
from odoo import fields, models


class ApprovalManagementApprover(models.Model):
    _name = 'approval.management.approver'
    _description = 'Approver of a Request'
    _inherit = ['approval.management.mixin']
    _order = 'request_id, level, id'
    _rec_name = 'level_name'

    request_id = fields.Many2one('approval.management.request', required=True, index=True, ondelete='cascade')
    level = fields.Integer(string="Level Number", required=True)
    level_name = fields.Char(string="Level", required=True)
    approval_type = fields.Selection(
        [('any', "Any one of them"), ('all', "Everyone")], string="How Many", required=True)
    user_id = fields.Many2one('res.users', string="Approver", index=True, ondelete='restrict')
    state = fields.Selection([
        ('waiting', "Not yet asked"),
        ('pending', "Awaited"),
        ('approved', "Approved"),
        ('rejected', "Rejected"),
        ('closed', "Not needed"),
        ('skipped', "Skipped"),
    ], string="Status", required=True, default='waiting')
    date = fields.Datetime(string="Decided On")
    decided_by_id = fields.Many2one('res.users', string="Decided By", ondelete='restrict')
    reason = fields.Char()
