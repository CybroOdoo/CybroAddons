# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Safa KB(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import fields, models


class ResPartner(models.Model):
    """
        Inherited Model res partner adding the credit details.
    """
    _inherit = "res.partner"

    credit_amount = fields.Float(compute='_compute_credit_amount',
                                 help='Here the credit amount for the '
                                      'associated customer.')
    allow_credit_amount = fields.Boolean(
        string='Allow credit payment when Order Amount is More Than Credit '
               'Balance',
        help='Field allows the customer to purchase if the credit amount is '
             'insufficient.')
    cust_credit_line_ids = fields.One2many('credit.detail.lines', 'customer_id',
                                           string='Credit Details',
                                           help='Credit details associated '
                                                'with the customer')

    def _compute_credit_amount(self):
        """ Compute function to get the credit amount of the associated
        customer"""
        for record in self:
            credit_count = self.env['credit.details'].search(
                [('customer_id', '=', record.id)])
            record.credit_amount = credit_count.credit_details_amount

    def credit_details(self):
        """ Function to return the credit details associated with the
        customer."""
        return {
            'name': self.env._('Credits'),
            'view_mode': 'list,form',
            'res_model': 'credit.details',
            'type': 'ir.actions.act_window',
            'domain': [('customer_id', '=', self.id)]
        }
