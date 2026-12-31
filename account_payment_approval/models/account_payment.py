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
from odoo import fields, models, _
from odoo.exceptions import  UserError


class AccountPayment(models.Model):
    """This class inherits model "account.payment" and adds required fields """
    _inherit = "account.payment"


    state = fields.Selection(selection_add=[
        ('waiting_approval', 'Waiting For Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], ondelete={
        'waiting_approval': 'set default',
        'approved': 'set default',
        'rejected': 'set default',
    }, tracking=True)

    def _get_config_param(self, key):
        param = self.env['ir.config_parameter'].sudo().search(
            [('key', '=', key)], limit=1)
        return param.value if param else False

    def _set_approval_state(self, state):
        if not self:
            return
        self.env.cr.execute(
            "UPDATE account_payment SET state = %s WHERE id = ANY(%s)",
            [state, list(self.ids)]
        )
        self.invalidate_recordset(['state'])

    def _compute_is_approve_person(self):
        """This function fetches the value of the
        'account_payment_approval.payment_approval' parameter and converts
        to integer, it checks if the current user's ID matches the ID
        stored in the 'approval_user_id' parameter. If both conditions are
        met, it sets the is_approve_person field to True"""
        approval = self._get_config_param(
            'account_payment_approval.payment_approval')
        approver_id = int(self._get_config_param(
            'account_payment_approval.approval_user_id') or 0)
        self.is_approve_person = True if (self.env.user.id == approver_id and
                                          approval) else False

    is_approve_person = fields.Boolean(string='Approving Person',
                                       compute=_compute_is_approve_person,
                                       help="Enable/disable if approving"
                                            " person.")

    def action_post(self):
        """Allow posting payments after approval in Odoo."""
        payments = self
        for payment in payments:
            if payment.state == 'waiting_approval':
                raise UserError(_("Only a draft or approved payment can be posted."))
        payments_to_check = payments.filtered(lambda p: p.state == 'draft')
        for payment in payments_to_check:
            if not payment._check_payment_approval():
                return
        approved_payments = payments.filtered(lambda p: p.state == 'approved')
        if approved_payments:
            approved_payments._set_approval_state('draft')
        return super().action_post()

    def _check_payment_approval(self):
        """This function checks the payment approval if payment_amount grater
         than amount,then state changed to waiting_approval """
        self.ensure_one()
        if self.state == "draft":
            first_approval = self._get_config_param(
                'account_payment_approval.payment_approval')
            if first_approval:
                amount = float(self._get_config_param(
                    'account_payment_approval.approval_amount') or 0.0)
                payment_currency_id = int(
                    self._get_config_param(
                        'account_payment_approval.approval_currency_id') or 0)
                payment_amount = self.amount
                if payment_currency_id:
                    if (self.currency_id and
                            self.currency_id.id != payment_currency_id):
                        currency_id = self.env['res.currency'].browse(
                            payment_currency_id)
                        payment_amount = self.currency_id._convert(
                            self.amount,
                            currency_id,
                            self.company_id,
                            self.date or fields.Date.today(),
                            round=True,
                        )
                if payment_amount > amount:
                    self._set_approval_state('waiting_approval')
                    return False
        return True

    def approve_transfer(self):
        """This function changes state to approved state if approving person
         approves payment"""
        if self.is_approve_person:
            self._set_approval_state('approved')

    def reject_transfer(self):
        """This function changes state to rejected state if approving person
                reject approval"""
        if self.is_approve_person:
            self._set_approval_state('rejected')
