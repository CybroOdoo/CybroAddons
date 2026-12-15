# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

import math

from odoo import fields, models
from odoo.exceptions import UserError


class CreditPayment(models.TransientModel):
    """
        Transient Model for managing credit payments in the payment journal.
    """
    _name = "credit.payment"
    _description = "Credit Payment"

    payment_journal = fields.Many2one('account.journal',
                                      string='Payment Journal', readonly=1,
                                      help='Represents the payment journal '
                                           'associated with the record.')
    credit_amount = fields.Float('Credit Amount',
                                 help='Credit amount to update the journal')
    partner_id = fields.Many2one('res.partner', help="customer value")
    credit_detail_id = fields.Many2one('credit.details', help="credit details here")

    credit_line_id = fields.Many2one('credit.detail.lines', readonly=True)

    def action_submit(self):
        """Post the payment and apply the submitted amount to the approved credit."""
        self.ensure_one()
        self.check_access('write')
        details = self.credit_detail_id
        credit_line = self.credit_line_id
        if not details or not self.partner_id or details.customer_id != self.partner_id:
            raise UserError(self.env._("Open the wizard from the customer's Credit Details."))
        self.partner_id._lock_credit_balance()
        if details.is_amount_updated:
            raise UserError(self.env._("This credit has already been updated in Accounting."))
        if not credit_line or credit_line != details.credit_details_ids[-1:]:
            raise UserError(self.env._("The approved credit has changed. Reopen the wizard."))
        currency = self.payment_journal.currency_id or self.payment_journal.company_id.currency_id
        if not math.isfinite(self.credit_amount) or currency.compare_amounts(self.credit_amount, 0) <= 0:
            raise UserError(self.env._("Enter a credit amount above zero."))
        amount = currency.round(self.credit_amount)

        manual_in_method = self.env.ref('account.account_payment_method_manual_in')
        payment_method_line = self.payment_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.payment_method_id == manual_in_method
        )[:1]
        vals = {
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_id.id,
            'amount': amount,
            'date': fields.Date.context_today(self),
            'journal_id': self.payment_journal.id,
        }
        if payment_method_line:
            vals['payment_method_line_id'] = payment_method_line.id
        payment_id = self.env['account.payment'].sudo().create(vals)
        payment_id.action_post()
        credit_line.write({
            'amount': amount,
            'updated_amount': credit_line.previous_credit_amount + amount,
        })
        details.write({'updated_amount': amount, 'is_amount_updated': True})
        self.partner_id.invalidate_recordset(['credit_amount'])
        return {'type': 'ir.actions.act_window_close'}
