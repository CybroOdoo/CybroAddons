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

from unittest.mock import Mock, patch

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.http import Response
from odoo.tests import tagged
from odoo.tests.common import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.customer_credit_payment_website.controllers.website_sale import WebsiteCreditCart
from odoo.addons.website_sale.tests.common import WebsiteSaleCommon


@tagged('post_install', '-at_install')
class TestCreditCheckout(WebsiteSaleCommon):

    @classmethod
    def setUpClass(cls):
        """Prepare the checkout users, customer cart, and credit payment fixtures."""
        super().setUpClass()
        cls.approver = new_test_user(
            cls.env, login='credit-approver',
            groups='customer_credit_payment_website.credit_approval_access',
            company_id=cls.cart.company_id.id,
        )
        cls.employee = new_test_user(
            cls.env, login='credit-employee', company_id=cls.cart.company_id.id,
        )
        cls.customer = new_test_user(
            cls.env, login='credit-customer', groups='base.group_portal',
            company_id=cls.cart.company_id.id,
        )
        cls.cart.partner_id = cls.customer.partner_id
        cls.credit_provider = cls.env.ref(
            'customer_credit_payment_website.payment_provider_credit'
        ).sudo()
        cls.credit_method = cls.env.ref(
            'customer_credit_payment_website.payment_method_credit_pay'
        ).sudo()
        cls.credit_provider.active = True
        cls.credit_product = cls.env.ref('customer_credit_payment_website.credit_product_0')

    def _create_transaction(self, provider=None, method=None, **values):
        """Create a cart transaction with overridable credit payment defaults."""
        provider = provider or self.credit_provider
        method = method or self.credit_method
        transactions = self.env['payment.transaction'].sudo().with_context(payment_safe_write=True)
        return transactions.create({
            'provider_id': provider.id,
            'payment_method_id': method.id,
            'partner_id': self.cart.partner_id.id,
            'currency_id': self.cart.currency_id.id,
            'amount': self.cart.amount_total,
            'operation': 'online_direct',
            'sale_order_ids': [Command.link(self.cart.id)],
            **values,
        })

    def _create_credit_request(self, amount):
        """Create a credit approval request for the test customer."""
        return self.env['credit.amount'].sudo().create({
            'customer_id': self.customer.partner_id.id,
            'amount': amount,
        })


    def test_settled_top_up_can_be_approved_once(self):
        """Verify repeated settlement and approval produce one credit ledger entry."""
        with self.mock_request(user=self.customer, sale_order_id=self.cart.id):
            response = WebsiteCreditCart().add_credit_to_cart(amount='50')
        self.assertEqual(response.location, '/shop/cart')
        self.assertEqual(self.cart.order_line.product_id, self.credit_product)
        self.assertEqual(self.cart.amount_total, 50)

        provider = self.env['payment.provider'].sudo().create({
            'name': 'Test Settlement',
            'company_id': self.cart.company_id.id,
        })
        method = self.env['payment.method'].sudo().create({
            'name': 'Test Settlement',
            'code': 'test_credit_settlement',
            'provider_id': provider.id,
        })
        tx = self._create_transaction(provider, method)
        requests = self.env['credit.amount'].sudo()
        domain = [('sale_order_id', '=', self.cart.id)]
        self.assertFalse(requests.search(domain))

        tx._set_done()
        # The dummy provider represents an external settlement and has no accounting journal.
        with patch.object(type(tx), '_should_create_payment', return_value=False):
            tx._post_process_with_lock()
            tx._post_process_with_lock()
        credit = requests.search(domain)
        self.assertEqual(len(credit), 1)
        self.assertEqual(credit.state, 'to_approve')
        self.assertEqual(credit.amount, 50)

        partner = self.customer.partner_id.sudo()
        self.assertEqual(partner.credit_amount, 0)
        credit.with_user(self.approver).action_approve()
        credit.with_user(self.approver).action_approve()
        self.assertEqual(credit.state, 'approved')
        self.assertEqual(partner.credit_amount, 50)
        self.assertEqual(len(partner.cust_credit_line_ids), 1)

    def test_checkout_debits_credit_once(self):
        """Verify repeated payment processing debits the customer balance once."""
        amount = self.cart.amount_total
        self.assertGreater(amount, 0)
        self._create_credit_request(amount * 2).with_user(self.approver).action_approve()

        tx = self._create_transaction()
        payment_data = {'reference': tx.reference, 'simulated_state': 'done'}
        tx._process(payment_data)
        tx._process(payment_data)

        self.assertEqual(tx.state, 'done')
        debits = self.env['debit.detail.lines'].sudo().search([
            ('payment_transaction_id', '=', tx.id),
        ])
        self.assertEqual(len(debits), 1)
        self.assertEqual(debits.debit_amount, -amount)
        self.assertAlmostEqual(self.customer.partner_id.sudo().credit_amount, amount, places=2)

    def test_insufficient_credit_returns_customer_to_payment(self):
        """Verify an insufficient balance leaves the ledger intact and renders the credit error page."""
        tx = self._create_transaction()
        tx._process({'reference': tx.reference, 'simulated_state': 'done'})

        self.assertEqual(tx.state, 'error')
        self.assertEqual(tx.landing_route, '/shop/credit/insufficient')
        self.assertFalse(self.env['debit.detail.lines'].sudo().search([
            ('payment_transaction_id', '=', tx.id),
        ]))

        with self.mock_request(user=self.customer, sale_order_id=self.cart.id) as request:
            rendered_response = Response()
            render = Mock(return_value=rendered_response)
            request.render = render
            response = WebsiteCreditCart().insufficient_credit()
        self.assertIs(response, rendered_response)
        render.assert_called_once_with(
            'customer_credit_payment_website.credit_error_details', {'name': self.cart.name},
        )

    def test_employee_cannot_manage_or_view_customer_credit(self):
        """Verify credit management and ledger access are restricted for an ordinary employee."""
        credit = self._create_credit_request(50)
        with self.assertRaises(AccessError):
            credit.with_user(self.employee).action_approve()
        with self.assertRaises(AccessError):
            credit.with_user(self.employee).write({'amount': 100})
        with self.assertRaises(AccessError):
            self.env['credit.details'].with_user(self.employee).search([])
        with self.assertRaises(AccessError):
            self.customer.partner_id.with_user(self.employee).write({'allow_credit_amount': True})
        self.assertEqual(credit.with_user(self.approver).read(['amount'])[0]['amount'], 50)

    def test_credit_provider_supports_test_mode_only(self):
        """Verify the provider capabilities and the restriction to test mode."""
        provider = self.credit_provider.sudo()
        self.assertEqual(provider._get_default_payment_method_codes(), {'credit_pay'})
        self.assertTrue(provider.support_tokenization)
        self.assertEqual(provider.support_manual_capture, 'partial')
        self.assertEqual(provider.support_refund, 'partial')
        with self.assertRaisesRegex(UserError, 'available in test mode only'), self.env.cr.savepoint():
            provider.is_live = True

    def test_tokenized_payment_uses_the_saved_simulated_state(self):
        """Verify a saved token supplies the simulated payment result for checkout."""
        validation = self._create_transaction(
            operation='validation', amount=0, tokenize=True, sale_order_ids=[],
        )
        validation._process({
            'reference': validation.reference,
            'simulated_state': 'done',
            'payment_details': '1234',
        })
        self.assertEqual(validation.state, 'done')
        self.assertTrue(validation.token_id)
        self.assertEqual(validation.token_id._build_display_name(), '1234')

        self.customer.partner_id.sudo().allow_credit_amount = True
        tx = self._create_transaction(operation='online_token')
        with self.assertRaisesRegex(UserError, 'not linked to a token'):
            tx._send_payment_request()
        tx.token_id = validation.token_id
        self.assertTrue(tx._get_processing_values()['credit_pay_access_token'])
        tx._send_payment_request()
        tx._process(tx.payment_data_ids.payload)
        self.assertEqual(tx.state, 'done')
        self.assertAlmostEqual(self.customer.partner_id.sudo().credit_amount, -tx.amount, places=2)

    def test_manual_capture_void_and_refund_update_credit(self):
        """Verify balance changes across authorization, partial capture, void, and refund."""
        self.credit_provider.sudo().capture_manually = True
        tx = self._create_transaction()
        amount = tx.amount
        self._create_credit_request(amount * 2).with_user(self.approver).action_approve()
        partner = self.customer.partner_id.sudo()

        tx._process({'reference': tx.reference, 'simulated_state': 'done'})
        self.assertEqual(tx.state, 'authorized')
        self.assertAlmostEqual(partner.credit_amount, amount * 2, places=2)

        partial_amount = tx.currency_id.round(amount / 2)
        capture = tx._capture(partial_amount)
        capture._process(capture.payment_data_ids.payload)
        self.assertEqual(capture.state, 'done')
        self.assertAlmostEqual(partner.credit_amount, amount * 2 - partial_amount, places=2)

        void = tx._void(tx.currency_id.round(amount - partial_amount))
        void._process(void.payment_data_ids.payload)
        self.assertEqual(void.state, 'cancel')
        self.assertAlmostEqual(partner.credit_amount, amount * 2 - partial_amount, places=2)

        refund = tx._refund(partial_amount)
        refund._process(refund.payment_data_ids.payload)
        self.assertEqual(refund.state, 'done')
        self.assertAlmostEqual(partner.credit_amount, amount * 2, places=2)

    def test_simulated_status_actions(self):
        """Verify each simulated status action transitions a pending transaction."""
        for action, expected_state in (
            ('action_credit_pay_set_done', 'done'),
            ('action_credit_pay_set_canceled', 'cancel'),
            ('action_credit_pay_set_error', 'error'),
        ):
            with self.subTest(action=action):
                tx = self._create_transaction(operation='validation', amount=0, sale_order_ids=[])
                tx._process({'reference': tx.reference, 'simulated_state': 'pending'})
                self.assertEqual(tx.state, 'pending')
                getattr(tx, action)()
                self.assertEqual(tx.state, expected_state)

    def test_credit_cannot_pay_for_a_top_up(self):
        """Verify the provider rejects credit-funded top-ups without debiting the balance."""
        with self.mock_request(user=self.customer, sale_order_id=self.cart.id):
            WebsiteCreditCart().add_credit_to_cart(amount='50')
        tx = self._create_transaction()
        tx._process({'reference': tx.reference, 'simulated_state': 'done'})
        self.assertEqual(tx.state, 'error')
        self.assertIn('Use another payment method', tx.state_message)
        self.assertEqual(self.customer.partner_id.sudo().credit_amount, 0)


@tagged('post_install', '-at_install')
class TestCreditAccounting(AccountTestInvoicingCommon):

    def test_post_approved_credit_once(self):
        """Verify the accounting wizard validates the approved credit and posts it once."""
        partner = self.partner_a.sudo()
        details = partner._get_credit_details()
        self.assertEqual(partner.credit_details()['domain'], [('customer_id', '=', partner.id)])
        with self.assertRaisesRegex(UserError, 'no approved credit'):
            details.action_update_account()

        credit = self.env['credit.amount'].sudo().create({
            'customer_id': partner.id,
            'amount': 50,
        })
        approver = new_test_user(
            self.env, login='accounting-credit-approver',
            groups='customer_credit_payment_website.credit_approval_access',
        )
        credit.with_user(approver).action_approve()
        action = details.action_update_account()
        self.assertEqual(action['res_model'], 'credit.payment')
        self.assertEqual(action['context']['default_credit_line_id'], details.credit_details_ids.id)
        journal = self.company_data['default_journal_bank']
        wizard = self.env['credit.payment'].sudo().with_context(**action['context']).create({
            'payment_journal': journal.id,
            'credit_amount': 0,
        })
        with self.assertRaisesRegex(UserError, 'above zero'):
            wizard.action_submit()
        line = wizard.credit_line_id
        wizard.credit_line_id = False
        with self.assertRaisesRegex(UserError, 'approved credit has changed'):
            wizard.action_submit()
        wizard.credit_line_id = line
        wizard.credit_amount = 60
        payments = self.env['account.payment'].sudo()
        domain = [('partner_id', '=', partner.id), ('journal_id', '=', journal.id)]
        existing_payments = payments.search(domain)

        self.assertEqual(wizard.action_submit(), {'type': 'ir.actions.act_window_close'})
        with self.assertRaisesRegex(UserError, 'already been updated'):
            wizard.action_submit()
        payment = payments.search(domain) - existing_payments
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, 60)
        self.assertIn(payment.state, ('paid', 'reconciled'))
        self.assertTrue(details.is_amount_updated)
        self.assertEqual(partner.credit_amount, 60)
