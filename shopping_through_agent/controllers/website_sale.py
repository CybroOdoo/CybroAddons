# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

from odoo.exceptions import AccessError, MissingError
from odoo.http import request, route

from odoo.addons.sale.controllers import portal as sale_portal
from odoo.addons.website_sale.controllers import main as website_sale_main
from odoo.addons.website_sale.controllers import payment as website_sale_payment


def _get_agent_customer():
    """Return the customer the current agent is shopping for.

    The customer id comes from the session, so it is checked against the
    customers assigned to the logged-in agent. An empty recordset is
    returned when there is no such customer.
    """
    partner = request.env.user.partner_id
    customer_id = (request.session.get('post_values') or {}).get('customer')
    if not partner.is_agent or not str(customer_id or '').isdigit():
        return request.env['res.partner']
    return request.env['res.partner'].sudo().search([
        ('id', '=', int(customer_id)),
        ('agent_id', '=', partner.id),
    ], limit=1)


def _get_agent_order_values(customer):
    """Values that move an order to the customer and link the agent."""
    return {
        'partner_id': customer.id,
        'partner_invoice_id': customer.id,
        'partner_shipping_id': customer.id,
        'agent_id': request.env.user.partner_id.id,
    }


class WebsiteSale(website_sale_main.WebsiteSale):
    """Class to inherit the functions in the website sale"""

    @route()
    def shop(self, page=0, category=None, search='', min_price=0.0,
             max_price=0.0, tags='', on_sale=None, in_stock=None, **post):
        """Store the customer chosen on the Agent Shop page in the session.
        Choosing another customer starts a new cart."""
        customer_id = post.get('customer')
        if customer_id:
            stored_values = request.session.get('post_values') or {}
            if stored_values.get('customer') != customer_id:
                request.env.website.sale_reset()
            request.session['post_values'] = {'customer': customer_id}
        return super().shop(page=page, category=category, search=search,
                            min_price=min_price, max_price=max_price,
                            tags=tags, on_sale=on_sale, in_stock=in_stock,
                            **post)

    def _get_shop_payment_values(self, order, **kwargs):
        """Show the customer's details on the payment page"""
        res = super()._get_shop_payment_values(order, **kwargs)
        customer = _get_agent_customer()
        if customer:
            order.write(_get_agent_order_values(customer))
            res['partner'] = customer
        return res

    def _prepare_shop_payment_confirmation_values(self, order):
        """Make sure the confirmed order belongs to the customer"""
        res = super()._prepare_shop_payment_confirmation_values(order)
        customer = _get_agent_customer()
        if customer:
            order.write(_get_agent_order_values(customer))
        return res

    @route()
    def shop_payment_confirmation(self, **post):
        """Function to remove the values of post_values from the session."""
        res = super().shop_payment_confirmation(**post)
        request.session['post_values'] = {}
        return res


class PaymentPortal(website_sale_payment.PaymentPortal):
    """Class to inherit the function to change the details of the
    transactions."""

    @route()
    def shop_payment_transaction(self, order_id, access_token, **kwargs):
        """Function to change the order details for delivery and invoice"""
        customer = _get_agent_customer()
        if customer:
            try:
                order = self._document_check_access(
                    'sale.order', int(order_id), access_token)
            except (AccessError, MissingError):
                order = False
            if order:
                order.write(_get_agent_order_values(customer))
                if not order.only_services and not order.carrier_id:
                    delivery_methods = order._get_delivery_methods()
                    if delivery_methods:
                        order._set_delivery_method(
                            order._get_preferred_delivery_method(
                                delivery_methods))
        return super().shop_payment_transaction(order_id, access_token,
                                                **kwargs)


class CustomerPortal(sale_portal.CustomerPortal):
    """Override portal order/quotation domain to include orders placed by the
    logged-in agent on behalf of their customers."""

    def _prepare_orders_domain(self, partner):
        """Extend the domain so that agents also see orders they created on
        behalf of customers (i.e. where agent_id = the current partner)."""
        domain = super()._prepare_orders_domain(partner)
        if partner.is_agent:
            return [
                '|',
                ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
                ('agent_id', '=', partner.id),
                ('state', '=', 'sale'),
            ]
        return domain

    def _prepare_quotations_domain(self, partner):
        """Extend the domain so that agents also see quotations they created on
        behalf of customers (i.e. where agent_id = the current partner)."""
        domain = super()._prepare_quotations_domain(partner)
        if partner.is_agent:
            return [
                '|',
                ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
                ('agent_id', '=', partner.id),
                ('state', '=', 'sent'),
            ]
        return domain
