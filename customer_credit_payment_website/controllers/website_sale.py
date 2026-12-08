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
from datetime import datetime
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.cart import Cart
from odoo.addons.website_sale.controllers.main import WebsiteSale


class CartInherit(Cart):
    """Inherit from Cart to override the /shop/cart route for adding
    credit product to the cart."""

    @http.route(
        route='/shop/cart', type='http', auth='public', website=True,
        sitemap=False,
    )
    def cart(self, id=None, access_token=None, revive_method='', **post):
        """
        Override of the cart controller to add the credit product
        to the shopping cart when an amount is submitted from the
        'Add Credit Balance' page.
        """
        amount = post.get('amount')
        if amount:
            order = request.website.sale_get_order(force_create=True)
            product_id = request.env.ref(
                'customer_credit_payment_website.credit_product_0').id
            order.update({
                'credit_amount_sale': amount,
                'order_line': [(5, 0, 0), (0, 0, {
                    'product_id': product_id,
                    'price_unit': amount,
                    'tax_ids': False,
                })]
            })
        return super().cart(
            id=id, access_token=access_token,
            revive_method=revive_method, **post,
        )


class WebsiteSaleInherit(WebsiteSale):
    """Inherit from WebsiteSale to override the /shop/confirmation route
    for credit payment processing."""

    @staticmethod
    def _add_debit_line(partner, amount):
        """ Add a debit line for the partner, creating the credit
        details first when the partner has none yet. """
        credit_detail = request.env['credit.details'].search(
            [('customer_id', '=', partner.id)], limit=1)
        if not credit_detail:
            credit_detail = request.env['credit.details'].create(
                {'customer_id': partner.id})
        credit_detail.write({
            'debit_details_ids': [(0, 0, {
                'debit_amount': -amount,
                'approve_date': datetime.now(),
                'previous_debit_amount': credit_detail.debit_amount,
                'updated_amount': -amount + credit_detail.debit_amount,
            })]
        })

    @http.route(
        route=['/shop/confirmation'], type='http', auth='public',
        website=True, sitemap=False,
    )
    def shop_payment_confirmation(self, **post):
        """ End of checkout process controller. Handles credit amount
        creation and debit details when using credit payment. """
        sale_order_id = request.session.get('sale_last_order_id')
        if not sale_order_id:
            return request.redirect('/shop')
        order = request.env['sale.order'].sudo().browse(sale_order_id)
        user_id = request.env.user
        partner = user_id.partner_id
        order_amount_total = order.amount_total
        payment_transaction = request.env['payment.transaction'].search(
            [('reference', '=', order.name)])
        payment_transaction_id = payment_transaction.provider_id
        credit_product_id = request.env.ref(
            'customer_credit_payment_website.credit_product_0').id
        credit_payment_provider_id = request.env.ref(
            'customer_credit_payment_website.payment_provider_credit').id
        has_credit_product = any(
            line.product_id.id == credit_product_id for line in
            order.order_line)
        if (has_credit_product and
                payment_transaction_id.id != credit_payment_provider_id):
            request.env['credit.amount'].create({
                'customer_id': partner.id,
                'amount': order_amount_total
            })
        elif (not has_credit_product and
              payment_transaction_id.id == credit_payment_provider_id):
            if order.amount_total < partner.credit_amount:
                self._add_debit_line(partner, order_amount_total)
            elif order.amount_total > partner.credit_amount:
                if not partner.allow_credit_amount:
                    return request.render(
                        'customer_credit_payment_website.credit_error_details',
                        {'name': order.name})
                else:
                    self._add_debit_line(partner, order_amount_total)
        values = self._prepare_shop_payment_confirmation_values(order)
        return request.render("website_sale.confirmation", values)
