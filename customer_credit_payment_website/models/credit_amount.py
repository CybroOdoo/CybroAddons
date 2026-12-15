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

from odoo import Command, fields, models
from odoo.exceptions import AccessError


class CreditAmount(models.Model):
    """
        Model for managing credit amounts associated with customers.
    """
    _name = "credit.amount"
    _description = "Credit Amount"
    _rec_name = 'customer_id'

    customer_id = fields.Many2one(
        'res.partner', string='Customer', required=1,
        help='Reference to the associated customer/partner.')
    sale_order_id = fields.Many2one('sale.order', copy=False, index=True)
    _sale_order_unique = models.Constraint(
        'UNIQUE(sale_order_id)', 'A credit top-up already exists for this order.',
    )
    amount = fields.Float(string="Amount",
                          help='The monetary amount associated with this '
                               'record.')
    approve_date = fields.Datetime(
        'Approve Date', default=fields.Datetime.now,
        help='Date and time when the record was approved.')
    state = fields.Selection(
        [('to_approve', 'Waiting for approve'), ('approved', 'Approved'), ],
        string='Stage', readonly=True, copy=False,
        index=True, default='to_approve',
        help='Current stage of the record, indicating whether it is waiting '
             'for approval or already approved.')
    hide_approve = fields.Boolean(
        'Approve', default=False,
        help='Boolean field indicating whether the approval action should be '
             'hidden or visible.')

    def action_approve(self):
        """Approve each pending request once and add its amount to the customer credit ledger."""
        if not self.env.user.has_group('customer_credit_payment_website.credit_approval_access'):
            raise AccessError(self.env._("You do not have permission to approve credit."))
        self.check_access('write')
        for credit in self:
            credit.lock_for_update()
            if credit.state == 'approved':
                continue
            credit.customer_id._lock_credit_balance()
            details = credit.customer_id._get_credit_details()
            previous_amount = details.credit_amount
            credit.write({
                'state': 'approved',
                'hide_approve': True,
                'approve_date': fields.Datetime.now(),
            })
            details.write({
                'updated_amount': credit.amount,
                'is_amount_updated': False,
                'credit_details_ids': [Command.create({
                    'amount': credit.amount,
                    'customer_id': credit.customer_id.id,
                    'previous_credit_amount': previous_amount,
                    'approve_date': credit.approve_date,
                    'updated_amount': previous_amount + credit.amount,
                })],
            })
            credit.customer_id.invalidate_recordset(['credit_amount'])
