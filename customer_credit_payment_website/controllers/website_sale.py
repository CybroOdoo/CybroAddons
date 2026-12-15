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

from odoo import Command, http
from odoo.exceptions import UserError
from odoo.http import request


class WebsiteCreditCart(http.Controller):

    @http.route('/shop/credit/insufficient', type='http', auth='user', website=True,
                methods=['GET'], sitemap=False)
    def insufficient_credit(self):
        """Show the credit error for the customer’s eligible unpaid cart or redirect to payment."""
        order = request.cart
        if not order or order.partner_id != request.env.user.partner_id or order._is_paid():
            return request.redirect('/shop/payment')
        if not order.transaction_ids.filtered(
            lambda tx: tx.provider_code == 'credit_pay' and tx.state == 'error'
            and tx.landing_route == '/shop/credit/insufficient'
        ):
            return request.redirect('/shop/payment')
        return request.render(
            'customer_credit_payment_website.credit_error_details', {'name': order.name},
        )

    @http.route('/credit/cart', type='http', auth='user', website=True, methods=['POST'])
    def add_credit_to_cart(self, amount=None, **_post):
        """Replace the website cart contents with a credit top-up for the requested amount."""
        website = request.env.website
        if not website.has_ecommerce_access():
            return request.redirect('/web/login')

        try:
            amount = float(amount)
        except (TypeError, ValueError, OverflowError):
            amount = 0
        if not math.isfinite(amount) or amount <= 0:
            raise UserError(request.env._("Enter a positive credit amount."))

        order = request.cart or website._create_cart()
        order._check_not_partially_paid()
        if order.transaction_ids.filtered(lambda tx: tx.state in ('pending', 'authorized', 'done')):
            raise UserError(request.env._("Finish the payment in progress before adding credit."))
        amount = order.currency_id.round(amount)
        if amount <= 0:
            raise UserError(request.env._("Enter a positive credit amount."))

        product = request.env.ref('customer_credit_payment_website.credit_product_0')
        order.write({
            'credit_amount_sale': amount,
            'order_line': [
                Command.clear(),
                Command.create({
                    'product_id': product.id,
                    'product_uom_qty': 1,
                    'price_unit': amount,
                    'tax_ids': [Command.clear()],
                }),
            ],
        })
        request.session['website_sale_cart_quantity'] = order.cart_quantity
        return request.redirect('/shop/cart')
