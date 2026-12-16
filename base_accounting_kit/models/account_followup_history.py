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
from odoo import api, fields, models


class AccountFollowupHistory(models.Model):
    """One follow-up sent to a customer: when, which level, how
    (email, letter or only logged), the overdue amount at that moment and
    who sent it; settled once all its invoices are paid, so the levels that
    get customers to pay can be seen."""
    _name = 'account.followup.history'
    _description = 'Follow-up History'
    _order = 'date desc, id desc'

    date = fields.Date(string="Sent On", required=True, default=fields.Date.context_today, readonly=True)
    partner_id = fields.Many2one('res.partner', string="Customer", required=True, readonly=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', string="Company", required=True, readonly=True,
                                 default=lambda self: self.env.company)
    level_id = fields.Many2one('followup.line', string="Level", readonly=True, ondelete='set null')
    channel = fields.Selection([('email', 'Email'), ('letter', 'Letter'), ('logged', 'Logged Only')],
                               string="Sent By", required=True, default='logged', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    overdue_amount = fields.Monetary(string="Overdue Then", readonly=True)
    user_id = fields.Many2one('res.users', string="Sent By User", readonly=True,
                              default=lambda self: self.env.user)
    move_ids = fields.Many2many('account.move', string="Invoices", readonly=True)
    settled = fields.Boolean(
        string="Paid Since", compute='_compute_settled', store=True,
        help="All the invoices this follow-up was about are paid now.")

    @api.depends('move_ids.payment_state')
    def _compute_settled(self):
        for history in self:
            history.settled = bool(history.move_ids) and all(
                state in ('paid', 'in_payment', 'reversed') for state in history.move_ids.mapped('payment_state'))
