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
"""Bounce, stop or void cheques."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import clean_context

RESULT_STATES = {'bounce': 'bounced', 'stop': 'stopped', 'void': 'void'}


class ChequeReturn(models.TransientModel):
    _name = 'cheque.return'
    _description = 'Bounce, Stop or Void Cheques'

    payment_ids = fields.Many2many('account.payment', string="Cheques", required=True)
    action = fields.Selection([('bounce', "Bounce Cheque"), ('stop', "Stop Payment"),
                               ('void', "Void Cheque")], required=True, default='bounce')
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
    reason = fields.Char(string="Reason", required=True)
    charge_amount = fields.Monetary(string="Bank Charge", currency_field='currency_id',
                                    help="Charge taken by the bank for the bounced cheque.")
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_id')
    charge_account_id = fields.Many2one(
        'account.account', string="Charge Account",
        domain="[('account_type', 'in', ('expense', 'expense_direct_cost'))]",
        help="Expense account of the bank charge when it is not recharged.")
    recharge = fields.Boolean(string="Recharge to Customer",
                              help="The customer owes the bank charge: it goes on their account.")
    create_task = fields.Boolean(string="Task for the Credit Controller", default=True)

    @api.depends('payment_ids')
    def _compute_currency_id(self):
        for wizard in self:
            wizard.currency_id = wizard.payment_ids[:1].company_id.currency_id or self.env.company.currency_id

    def action_confirm(self):
        self.ensure_one()
        if self.action == 'bounce' and self.charge_amount and not self.recharge \
                and not self.charge_account_id:
            raise UserError(_("Choose the account of the bank charge, or recharge it to the customer."))
        allowed = {'bounce': ('received', 'deposited', 'cleared'), 'stop': ('issued',),
                   'void': ('issued',)}[self.action]
        # the dialog's context holds default_payment_ids: entries created
        # with it would take the payment over (account.move.payment_ids)
        payments = self.payment_ids.with_context(clean_context(self.env.context))
        payments._check_cheque_state(allowed, dict(self._fields['action'].selection)[self.action])
        for payment in payments:
            reversal = payment._cheque_reverse(self.date, self.reason)
            vals = {
                'cheque_state': RESULT_STATES[self.action],
                'cheque_return_date': self.date,
                'cheque_return_reason': self.reason,
                'cheque_reversal_move_id': reversal.id,
            }
            if self.action == 'bounce' and self.charge_amount:
                vals['cheque_charge_move_id'] = payment._cheque_charge(
                    self.date, self.charge_amount, self.charge_account_id, self.recharge).id
            payment.write(vals)
            payment.message_post(body=_("%(action)s on %(date)s: %(reason)s",
                                        action=dict(self._fields['action'].selection)[self.action],
                                        date=self.date, reason=self.reason))
        if self.action == 'bounce' and self.create_task:
            payments._cheque_controller_task(self.reason)
        return {'type': 'ir.actions.act_window_close'}
