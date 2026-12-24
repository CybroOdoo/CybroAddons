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

from unittest.mock import patch

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TransactionCase

from odoo.addons.sale.controllers import portal as sale_portal
from odoo.addons.shopping_through_agent.controllers import (
    shopping_through_agent as agent_controller,
)
from odoo.addons.shopping_through_agent.controllers import (
    website_sale as agent_website_sale,
)
from odoo.addons.website_sale.controllers import main as website_sale_main
from odoo.addons.website_sale.controllers import (
    payment as website_sale_payment,
)
from odoo.addons.website_sale.tests.common import MockRequest


def call_endpoint(controller, method_name, *args, **kwargs):
    """Call a ``@route`` method without the HTTP response wrapper."""
    endpoint = getattr(type(controller), method_name).original_endpoint
    return endpoint(controller, *args, **kwargs)


class AgentShopCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('base.default_website')
        group_portal = cls.env.ref('base.group_portal')
        cls.agent_user = cls.env['res.users'].with_context(
            no_reset_password=True,
        ).create({
            'name': 'Agent User',
            'login': 'agent.shop.user',
            'password': 'agent.shop.user',
            'email': 'agent.shop.user@example.com',
            'group_ids': [Command.set([group_portal.id])],
        })
        cls.agent = cls.agent_user.partner_id
        cls.agent.is_agent = True
        cls.non_agent_user = cls.env['res.users'].with_context(
            no_reset_password=True,
        ).create({
            'name': 'Non Agent User',
            'login': 'non.agent.shop.user',
            'email': 'non.agent.shop.user@example.com',
            'group_ids': [Command.set([group_portal.id])],
        })
        cls.customer = cls.env['res.partner'].create({
            'name': 'Agent Customer',
            'email': 'agent.customer@example.com',
            'agent_id': cls.agent.id,
        })
        cls.other_customer = cls.env['res.partner'].create({
            'name': 'Customer Of Nobody',
            'email': 'other.customer@example.com',
        })
        cls.goods = cls.env['product.product'].create({
            'name': 'Agent Goods',
            'type': 'consu',
            'list_price': 100.0,
        })
        cls.service = cls.env['product.product'].create({
            'name': 'Agent Service',
            'type': 'service',
            'list_price': 50.0,
        })
        cls.carrier = cls.env['delivery.carrier'].create({
            'name': 'Agent Delivery',
            'delivery_type': 'fixed',
            'fixed_price': 5.0,
            'product_id': cls.env['product.product'].create({
                'name': 'Agent Delivery Charge',
                'type': 'service',
            }).id,
        })

    def _create_order(self, product):
        return self.env['sale.order'].create({
            'partner_id': self.agent.id,
            'website_id': self.website.id,
            'order_line': [Command.create({'product_id': product.id})],
        })

    def _mock_request(self, user, customer=None):
        """Mock request of `user`, optionally shopping for `customer`."""
        request = self.enterContext(
            MockRequest(self.env(user=user), website=self.website))
        if customer is not None:
            request.session['post_values'] = {'customer': str(customer)}
        return request


@tagged('post_install', '-at_install')
class TestAgentCustomer(AgentShopCommon):

    def test_customer_of_the_agent_is_returned(self):
        self._mock_request(self.agent_user, self.customer.id)
        self.assertEqual(agent_website_sale._get_agent_customer(),
                         self.customer)

    def test_customer_of_another_agent_is_refused(self):
        self._mock_request(self.agent_user, self.other_customer.id)
        self.assertFalse(agent_website_sale._get_agent_customer())

    def test_non_agent_cannot_shop_for_a_customer(self):
        self._mock_request(self.non_agent_user, self.customer.id)
        self.assertFalse(agent_website_sale._get_agent_customer())

    def test_no_or_invalid_customer_in_session(self):
        self._mock_request(self.agent_user)
        self.assertFalse(agent_website_sale._get_agent_customer())
        self._mock_request(self.agent_user, 'not-an-id')
        self.assertFalse(agent_website_sale._get_agent_customer())


@tagged('post_install', '-at_install')
class TestWebsiteSaleController(AgentShopCommon):

    def setUp(self):
        super().setUp()
        self.controller = agent_website_sale.WebsiteSale()

    def test_shop_stores_customer_and_resets_cart_on_change(self):
        request = self._mock_request(self.agent_user)
        reset = patch.object(type(self.website), 'sale_reset')
        core_shop = patch.object(website_sale_main.WebsiteSale, 'shop',
                                 return_value='shop page')
        with reset as sale_reset, core_shop as shop:
            result = call_endpoint(self.controller, 'shop',
                                   customer=str(self.customer.id))
            self.assertEqual(result, 'shop page')
            self.assertEqual(request.session['post_values'],
                             {'customer': str(self.customer.id)})
            sale_reset.assert_called_once()
            self.assertEqual(shop.call_args.kwargs['customer'],
                             str(self.customer.id))

            # Same customer again: the cart is kept.
            call_endpoint(self.controller, 'shop',
                          customer=str(self.customer.id))
            sale_reset.assert_called_once()

            # Browsing the shop without a customer keeps the selection.
            call_endpoint(self.controller, 'shop', search='desk')
            sale_reset.assert_called_once()
            self.assertEqual(request.session['post_values'],
                             {'customer': str(self.customer.id)})

    def test_payment_values_use_the_customer(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user, self.customer.id)
        with patch.object(website_sale_main.WebsiteSale,
                          '_get_shop_payment_values',
                          return_value={'partner': self.agent}):
            values = self.controller._get_shop_payment_values(order)
        self.assertEqual(values['partner'], self.customer)
        self.assertEqual(order.partner_id, self.customer)
        self.assertEqual(order.partner_invoice_id, self.customer)
        self.assertEqual(order.partner_shipping_id, self.customer)
        self.assertEqual(order.agent_id, self.agent)

    def test_payment_values_without_customer_are_unchanged(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user)
        with patch.object(website_sale_main.WebsiteSale,
                          '_get_shop_payment_values',
                          return_value={'partner': self.agent}):
            values = self.controller._get_shop_payment_values(order)
        self.assertEqual(values['partner'], self.agent)
        self.assertEqual(order.partner_id, self.agent)
        self.assertFalse(order.agent_id)

    def test_confirmation_values_use_the_customer(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user, self.customer.id)
        with patch.object(website_sale_main.WebsiteSale,
                          '_prepare_shop_payment_confirmation_values',
                          return_value={'order': order}):
            values = self.controller._prepare_shop_payment_confirmation_values(
                order)
        self.assertEqual(values, {'order': order})
        self.assertEqual(order.partner_id, self.customer)
        self.assertEqual(order.agent_id, self.agent)

    def test_confirmation_values_without_customer_are_unchanged(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user)
        with patch.object(website_sale_main.WebsiteSale,
                          '_prepare_shop_payment_confirmation_values',
                          return_value={'order': order}):
            self.controller._prepare_shop_payment_confirmation_values(order)
        self.assertEqual(order.partner_id, self.agent)

    def test_confirmation_page_clears_the_customer(self):
        request = self._mock_request(self.agent_user, self.customer.id)
        with patch.object(website_sale_main.WebsiteSale,
                          'shop_payment_confirmation',
                          return_value='confirmation page'):
            result = call_endpoint(self.controller,
                                   'shop_payment_confirmation')
        self.assertEqual(result, 'confirmation page')
        self.assertEqual(request.session['post_values'], {})


@tagged('post_install', '-at_install')
class TestPaymentPortalController(AgentShopCommon):

    def setUp(self):
        super().setUp()
        self.controller = agent_website_sale.PaymentPortal()
        core = patch.object(website_sale_payment.PaymentPortal,
                            'shop_payment_transaction',
                            return_value={'state': 'draft'})
        self.core_transaction = core.start()
        self.addCleanup(core.stop)
        delivery = patch.object(type(self.env['sale.order']),
                                '_get_delivery_methods',
                                return_value=self.carrier)
        self.delivery_methods = delivery.start()
        self.addCleanup(delivery.stop)

    def _pay(self, order, access_token=None):
        token = access_token or order._portal_ensure_token()
        return call_endpoint(self.controller, 'shop_payment_transaction',
                             order.id, token)

    def test_transaction_moves_order_to_customer_and_sets_delivery(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user, self.customer.id)
        self.assertEqual(self._pay(order), {'state': 'draft'})
        self.assertEqual(order.partner_id, self.customer)
        self.assertEqual(order.partner_invoice_id, self.customer)
        self.assertEqual(order.partner_shipping_id, self.customer)
        self.assertEqual(order.agent_id, self.agent)
        self.assertEqual(order.carrier_id, self.carrier)
        self.core_transaction.assert_called_once()

    def test_transaction_without_delivery_method(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user, self.customer.id)
        self.delivery_methods.return_value = self.env['delivery.carrier']
        self._pay(order)
        self.assertEqual(order.partner_id, self.customer)
        self.assertFalse(order.carrier_id)

    def test_transaction_for_services_needs_no_delivery(self):
        order = self._create_order(self.service)
        self._mock_request(self.agent_user, self.customer.id)
        self._pay(order)
        self.assertEqual(order.partner_id, self.customer)
        self.assertFalse(order.carrier_id)
        self.delivery_methods.assert_not_called()

    def test_transaction_with_wrong_token_does_not_change_order(self):
        """An order the agent cannot access is never modified."""
        order = self._create_order(self.goods)
        order.partner_id = self.other_customer
        self._mock_request(self.agent_user, self.customer.id)
        self._pay(order, access_token='wrong-token')
        self.assertEqual(order.partner_id, self.other_customer)
        self.assertFalse(order.agent_id)
        # The core method still runs and refuses the token.
        self.core_transaction.assert_called_once()

    def test_transaction_without_customer_does_not_change_order(self):
        order = self._create_order(self.goods)
        self._mock_request(self.agent_user)
        self._pay(order)
        self.assertEqual(order.partner_id, self.agent)


@tagged('post_install', '-at_install')
class TestCustomerPortalController(AgentShopCommon):

    def setUp(self):
        super().setUp()
        self.controller = agent_website_sale.CustomerPortal()
        self.core = sale_portal.CustomerPortal()
        self.agent_order = self._create_order(self.goods)
        self.agent_order.write({
            'partner_id': self.customer.id,
            'agent_id': self.agent.id,
        })
        self.agent_order.action_quotation_sent()
        self.other_order = self._create_order(self.goods)
        self.other_order.write({'partner_id': self.other_customer.id})
        self.other_order.action_quotation_sent()

    def _search(self, domain):
        return self.env['sale.order'].search(domain)

    def test_agent_sees_quotations_and_orders_of_customers(self):
        quotations = self._search(
            self.controller._prepare_quotations_domain(self.agent))
        self.assertIn(self.agent_order, quotations)
        self.assertNotIn(self.other_order, quotations)

        self.agent_order.action_confirm()
        orders = self._search(
            self.controller._prepare_orders_domain(self.agent))
        self.assertIn(self.agent_order, orders)
        self.assertNotIn(self.other_order, orders)

    def test_non_agent_keeps_the_standard_domains(self):
        partner = self.non_agent_user.partner_id
        self.assertEqual(
            self.controller._prepare_quotations_domain(partner),
            self.core._prepare_quotations_domain(partner))
        self.assertEqual(
            self.controller._prepare_orders_domain(partner),
            self.core._prepare_orders_domain(partner))


@tagged('post_install', '-at_install')
class TestAgentShopPage(HttpCase):

    def test_agent_shop_page_lists_only_own_customers(self):
        agent_user = self.env['res.users'].with_context(
            no_reset_password=True,
        ).create({
            'name': 'Agent Page User',
            'login': 'agent.page.user',
            'password': 'agent.page.user',
            'group_ids': [Command.set([self.env.ref('base.group_portal').id])],
        })
        agent_user.partner_id.is_agent = True
        self.env['res.partner'].create([{
            'name': 'Listed Agent Customer',
            'agent_id': agent_user.partner_id.id,
        }, {
            'name': 'Hidden Other Customer',
        }])
        self.assertTrue(agent_controller.Agent)
        self.authenticate('agent.page.user', 'agent.page.user')
        response = self.url_open('/agent/shop')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Listed Agent Customer', response.text)
        self.assertNotIn('Hidden Other Customer', response.text)
