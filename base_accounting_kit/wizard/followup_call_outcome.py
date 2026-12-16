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
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

OUTCOMES = [
    ('reached', 'Reached, No Commitment'),
    ('no_answer', 'No Answer'),
    ('promise', 'Promised to Pay'),
    ('dispute', 'Disputed an Invoice'),
    ('call_back', 'Call Back Later'),
]


class FollowupCallOutcome(models.TransientModel):
    """Record Call on the customer follow-up: what came out of a
    call to the customer fills the follow-up: a payment promise, invoices
    in dispute or a call-back task; a note goes to the chatter."""
    _name = 'followup.call.outcome'
    _description = 'Call Outcome'

    partner_id = fields.Many2one('res.partner', string="Customer", required=True, readonly=True)
    outcome = fields.Selection(OUTCOMES, string="Outcome", required=True, default='reached')
    note = fields.Text(string="Notes")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    promise_amount = fields.Monetary(string="Promised Amount")
    promise_date = fields.Date(string="Will Pay By")
    open_move_ids = fields.Many2many('account.move', compute='_compute_open_move_ids')
    dispute_move_ids = fields.Many2many(
        'account.move', 'followup_call_outcome_dispute_rel', string="Disputed Invoices",
        domain="[('id', 'in', open_move_ids)]")
    dispute_reason = fields.Char(string="Disputed Because")
    call_back_date = fields.Date(string="Call Back On")

    @api.depends('partner_id')
    def _compute_open_move_ids(self):
        for wizard in self:
            wizard.open_move_ids = wizard.partner_id.invoice_list.filtered(lambda m: m.move_type == 'out_invoice')

    @api.onchange('outcome')
    def _onchange_outcome(self):
        if self.outcome == 'promise' and not self.promise_amount:
            self.promise_amount = self.partner_id.total_overdue or self.partner_id.total_due

    def action_confirm(self):
        self.ensure_one()
        partner = self.partner_id
        label = dict(OUTCOMES)[self.outcome]
        details = []
        if self.outcome == 'promise':
            if not self.promise_date or self.promise_amount <= 0:
                raise UserError(_("Enter the promised amount and the date."))
            self.env['account.payment.promise'].create({
                'partner_id': partner.id, 'amount': self.promise_amount,
                'date_promised': self.promise_date, 'note': self.note})
            details.append(_("%(amount)s by %(date)s", amount=self.currency_id.format(self.promise_amount),
                             date=self.promise_date))
        elif self.outcome == 'dispute':
            if not self.dispute_move_ids:
                raise UserError(_("Choose the disputed invoices."))
            self.dispute_move_ids.write({'in_dispute': True, 'dispute_note': self.dispute_reason or False})
            details.append(", ".join(self.dispute_move_ids.mapped('name')))
        if self.call_back_date and self.outcome in ('call_back', 'no_answer', 'reached'):
            partner.activity_schedule(
                'mail.mail_activity_data_call', date_deadline=self.call_back_date,
                summary=_("Call back %s", partner.name), note=self.note or False,
                user_id=(partner.collector_id or partner.user_id or self.env.user).id)
            details.append(_("call back on %s", self.call_back_date))
        elif self.outcome == 'call_back':
            raise UserError(_("Enter the date to call back."))
        body = Markup("<b>%s</b>") % _("Call: %s", label)
        if details:
            body += Markup(" — %s") % "; ".join(str(d) for d in details)
        if self.note:
            body += Markup("<br/>%s") % self.note
        partner.message_post(body=body)
        return {'type': 'ir.actions.act_window_close'}
