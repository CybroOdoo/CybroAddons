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

from odoo import fields, models


class ResPartner(models.Model):
    """
        Inherited Model res partner adding the credit details.
    """
    _inherit = "res.partner"

    credit_amount = fields.Float(compute='_compute_credit_amount',
                                 groups='customer_credit_payment_website.credit_approval_access',
                                 string='Credit Amount',
                                 help='Here the credit amount for the '
                                      'associated customer.')
    allow_credit_amount = fields.Boolean(
        groups='customer_credit_payment_website.credit_approval_access',
        string='Allow credit payment when Order Amount is More Than Credit '
               'Balance',
        help='Field allows the customer to purchase if the credit amount is '
             'insufficient.')
    cust_credit_line_ids = fields.One2many('credit.detail.lines', 'customer_id',
                                           string='Credit Details',
                                           groups='customer_credit_payment_website.credit_approval_access',
                                           help='Credit details associated '
                                                'with the customer')

    def _compute_credit_amount(self):
        """ Compute function to get the credit amount of the associated
        customer"""
        for record in self:
            credit_count = self.env['credit.details'].search(
                [('customer_id', '=', record.id)])
            record.credit_amount = sum(credit_count.mapped('credit_details_amount'))

    def _lock_credit_balance(self):
        """Serialize credit balance updates by updating the shared partner row."""
        self.ensure_one()
        # Update the shared row so concurrent payments retry with a fresh balance.
        self.env.cr.execute(
            'UPDATE res_partner SET write_date = write_date WHERE id = %s', [self.id],
        )

    def _get_credit_details(self):
        """Get or create the customer credit details record with elevated access."""
        self.ensure_one()
        Details = self.env['credit.details'].sudo()
        return Details.search([('customer_id', '=', self.id)], limit=1) or Details.create({
            'customer_id': self.id,
        })

    def credit_details(self):
        """ Function to return the credit details associated with the
        customer."""
        self.ensure_one()
        self.check_access('read')
        self.env['credit.details'].check_access('read')
        return {
            'name': self.env._('Credits'),
            'view_mode': 'list,form',
            'res_model': 'credit.details',
            'type': 'ir.actions.act_window',
            'domain': [('customer_id', '=', self.id)]
        }


class AccountPayment(models.Model):
    """ Inherited the Model "account.payment" to add the customer details """
    _inherit = "account.payment"

    customer_credit_payment_id = fields.Many2one('res.partner',
                                                 string='Customer',
                                                 help='The customer details '
                                                      'add to the account '
                                                      'payment.')
