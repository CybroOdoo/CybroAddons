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

from odoo import api, fields, models


class SaleOrder(models.Model):
    """ Inherited SaleOrder to add the field"""
    _inherit = 'sale.order'

    credit_amount_sale = fields.Float(string='Credit amount website',
                                      help='The credit amount used in the '
                                           'website')


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.depends('order_id.credit_amount_sale')
    def _compute_price_unit(self):
        """Use the selected top-up amount for credit lines in draft website orders."""
        product = self.env.ref(
            'customer_credit_payment_website.credit_product_0', raise_if_not_found=False,
        )
        top_up_lines = self.filtered(
            lambda line: product
            and line.product_id == product
            and line.order_id.website_id
            and line.order_id.credit_amount_sale > 0
            and line.order_id.state == 'draft'
        )
        super(SaleOrderLine, self - top_up_lines)._compute_price_unit()
        for line in top_up_lines:
            line.price_unit = line.order_id.credit_amount_sale
            line.technical_price_unit = line.price_unit
