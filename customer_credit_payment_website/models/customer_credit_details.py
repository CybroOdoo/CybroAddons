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


class CustomerCreditDetails(models.Model):
    """ Model to get the customer credit details """
    _name = 'customer.credit.details'
    _description = "Customer Credit Details"

    customer_credit_id = fields.Many2one('res.partner', string='Customer Id',
                                         help='To attach with the customer '
                                              'model')
    customer_credit_details_id = fields.Many2one('credit.detail.lines',
                                                 help='The field to get the '
                                                      'customer credit details')
    date = fields.Date(
                       help='The date field for the associated credit detail '
                            'lines.')
    amount = fields.Float(help='To get the credit amount for the partner')
    previous_credit_amount = fields.Float(help='The previous credit amount '
                                               'associated with the partner.')
    updated_amount = fields.Float(
                                  help='The Updated amount associated with '
                                       'the partner.')
