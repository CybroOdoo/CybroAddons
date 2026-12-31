################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.info)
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
################################################################################
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.point_of_sale.models.pos_order import PosOrder as BasePosOrder


class TestPosOrder(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payment_method = cls.env['pos.payment.method'].create({
            'name': 'Test Pay Later',
            'type': 'pay_later',
            'company_id': cls.env.company.id,
        })
        cls.config = cls.env['pos.config'].create({
            'name': 'Partial Payment Test Config',
            'company_id': cls.env.company.id,
            'partial_payment': True,
            'payment_method_ids': [(6, 0, cls.payment_method.ids)],
        })

    def setUp(self):
        super().setUp()
        self.config = self.__class__.config

    def open_new_session(self):
        session = self.config.current_session_id
        if not session:
            session = self.env['pos.session'].create({
                'config_id': self.config.id,
                'user_id': self.env.uid,
                'state': 'opened',
            })
        elif session.state != 'opened':
            session.write({'state': 'opened'})
        return session

    def _create_basic_order(self, **extra_vals):
        if not self.config.current_session_id:
            self.open_new_session()
        vals = {
            'name': extra_vals.pop('name', 'Partial Payment Test Order'),
            'company_id': self.env.company.id,
            'session_id': self.config.current_session_id.id,
            'config_id': self.config.id,
            'pricelist_id': self.config.pricelist_id.id,
            'amount_tax': 0.0,
            'amount_total': 100.0,
            'amount_paid': 0.0,
            'amount_return': 0.0,
        }
        vals.update(extra_vals)
        return self.env['pos.order'].create(vals)

    def test_compute_due_amount_uses_paid_amount(self):
        order = self._create_basic_order(amount_total=100.0, amount_paid=35.0)

        order._compute_due_amount()

        self.assertEqual(order.due_amount, 65.0)

    def test_order_fields_includes_partial_payment_flag(self):
        ui_order = {'is_partial_payment': True}

        with patch.object(BasePosOrder, '_order_fields', return_value={}, create=True):
            vals = self.env['pos.order']._order_fields(ui_order)

        self.assertTrue(vals['is_partial_payment'])

    def test_action_pos_order_paid_allows_underpaid_order_when_enabled(self):
        self.config.partial_payment = True
        order = self._create_basic_order(amount_total=100.0, amount_paid=25.0)

        result = order.action_pos_order_paid()

        self.assertTrue(result)
        self.assertEqual(order.state, 'paid')

    def test_action_pos_order_paid_blocks_underpaid_order_when_disabled(self):
        self.env['pos.config'].search([]).write({'partial_payment': False})
        order = self._create_basic_order(amount_total=100.0, amount_paid=25.0)

        with self.assertRaises(UserError):
            order.action_pos_order_paid()

    def test_search_partial_order_ids_returns_matching_partial_orders(self):
        partial_order = self._create_basic_order(
            name='Partial Order',
            is_partial_payment=True,
            state='paid',
        )
        self._create_basic_order(
            name='Regular Order',
            is_partial_payment=False,
            state='paid',
        )

        result = self.env['pos.order'].search_partial_order_ids(
            self.config.id,
            [],
            10,
            0,
        )

        self.assertEqual(result['totalCount'], 1)
        self.assertEqual(result['orders'][0][0], partial_order.id)
        self.assertIsInstance(result['orders'][0][1], str)


class TestPosPartialPaymentFlow(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.env.user.group_ids += cls.env.ref('point_of_sale.group_pos_manager')

        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'Cash Partial Flow',
            'type': 'cash',
            'company_id': cls.company.id,
            'code': 'CSHP',
            'sequence': 10,
            'profit_account_id': cls.company_data['default_account_revenue'].id,
            'loss_account_id': cls.company_data['default_account_expense'].id,
        })
        cls.sale_journal = cls.env['account.journal'].create({
            'name': 'Sale Partial Flow',
            'type': 'sale',
            'company_id': cls.company.id,
            'code': 'SALP',
            'sequence': 11,
        })
        cls.cash_pm = cls.env['pos.payment.method'].create({
            'name': 'Cash',
            'type': 'cash',
            'journal_id': cls.cash_journal.id,
            'company_id': cls.company.id,
        })
        cls.config = cls.env['pos.config'].create({
            'name': 'Partial Payment Accounting Config',
            'company_id': cls.company.id,
            'journal_id': cls.sale_journal.id,
            'partial_payment': True,
            'payment_method_ids': [(6, 0, cls.cash_pm.ids)],
        })
        cls.tax_15 = cls.env['account.tax'].create({
            'name': 'Tax 15%',
            'amount': 15.0,
            'type_tax_use': 'sale',
            'company_id': cls.company.id,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Desk Chair Partial',
            'list_price': 100.0,
            'available_in_pos': True,
            'taxes_id': [(6, 0, cls.tax_15.ids)],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Partial Flow Partner'})

    def _open_session(self):
        self.config.open_ui()
        session = self.config.current_session_id
        session.set_opening_control(0, '')
        return session

    def test_sync_partial_payment_creates_invoice_with_paid_and_due_amounts(self):
        session = self._open_session()
        sync_data = self.env['pos.order'].with_context(generate_pdf=False).sync_from_ui([{
            'name': '/',
            'pos_reference': '262-1-000101',
            'uuid': '00000000-0000-4000-8000-000000000101',
            'session_id': session.id,
            'company_id': self.company.id,
            'partner_id': self.partner.id,
            'to_invoice': True,
            'is_partial_payment': True,
            'state': 'paid',
            'amount_tax': 15.0,
            'amount_total': 115.0,
            'amount_paid': 40.0,
            'amount_return': 0.0,
            'lines': [Command.create({
                'product_id': self.product.id,
                'full_product_name': self.product.name,
                'qty': 1,
                'price_unit': 100.0,
                'price_subtotal': 100.0,
                'price_subtotal_incl': 115.0,
                'tax_ids': [(6, 0, self.tax_15.ids)],
            })],
            'payment_ids': [Command.create({
                'payment_method_id': self.cash_pm.id,
                'amount': 40.0,
            })],
        }])

        order = self.env['pos.order'].browse(sync_data['pos.order'][0]['id'])
        invoice = order.account_move

        self.assertEqual(order.state, 'paid')
        self.assertTrue(order.is_partial_payment)
        self.assertTrue(order.is_singly_invoiced)
        self.assertTrue(invoice)
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.payment_state, 'partial')
        self.assertEqual(invoice.amount_total, 115.0)
        self.assertEqual(invoice.amount_residual, 75.0)
        self.assertEqual(order.amount_paid, 40.0)
        self.assertEqual(order.due_amount, 75.0)
        self.assertEqual(len(invoice.invoice_payments_widget['content']), 1)
        self.assertEqual(invoice.invoice_payments_widget['content'][0]['amount'], 40.0)

        # Session closing succeeds for partially paid invoiced orders
        closing = session.close_session_from_ui({self.cash_pm.id: 40.0})
        self.assertTrue(closing['status'])
        self.assertEqual(session.state, 'closed')
        self.assertEqual(order.state, 'done')

    def test_sync_partial_payment_zero_paid_creates_open_invoice(self):
        session = self._open_session()
        sync_data = self.env['pos.order'].with_context(generate_pdf=False).sync_from_ui([{
            'name': '/',
            'pos_reference': '262-1-000102',
            'uuid': '00000000-0000-4000-8000-000000000102',
            'session_id': session.id,
            'company_id': self.company.id,
            'partner_id': self.partner.id,
            'to_invoice': True,
            'is_partial_payment': True,
            'state': 'paid',
            'amount_tax': 15.0,
            'amount_total': 115.0,
            'amount_paid': 0.0,
            'amount_return': 0.0,
            'lines': [Command.create({
                'product_id': self.product.id,
                'full_product_name': self.product.name,
                'qty': 1,
                'price_unit': 100.0,
                'price_subtotal': 100.0,
                'price_subtotal_incl': 115.0,
                'tax_ids': [(6, 0, self.tax_15.ids)],
            })],
            'payment_ids': [],
        }])

        order = self.env['pos.order'].browse(sync_data['pos.order'][0]['id'])
        invoice = order.account_move

        self.assertEqual(order.state, 'paid')
        self.assertTrue(order.is_partial_payment)
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.payment_state, 'not_paid')
        self.assertEqual(invoice.amount_total, 115.0)
        self.assertEqual(invoice.amount_residual, 115.0)
        self.assertEqual(order.amount_paid, 0.0)
        self.assertEqual(order.due_amount, 115.0)

    def test_cash_change_is_netted_in_invoice_payment_accounting(self):
        session = self._open_session()
        sync_data = self.env['pos.order'].with_context(generate_pdf=False).sync_from_ui([{
            'name': '/',
            'pos_reference': '262-1-000104',
            'uuid': '00000000-0000-4000-8000-000000000104',
            'session_id': session.id,
            'company_id': self.company.id,
            'partner_id': self.partner.id,
            'to_invoice': True,
            'is_partial_payment': True,
            'state': 'paid',
            'amount_tax': 0.0,
            'amount_total': 100.0,
            'amount_paid': 110.0,
            'amount_return': -10.0,
            'lines': [Command.create({
                'product_id': self.product.id,
                'full_product_name': self.product.name,
                'qty': 1,
                'price_unit': 100.0,
                'price_subtotal': 100.0,
                'price_subtotal_incl': 100.0,
                'tax_ids': [],
            })],
            'payment_ids': [Command.create({
                'payment_method_id': self.cash_pm.id,
                'amount': 110.0,
            })],
        }])

        order = self.env['pos.order'].browse(sync_data['pos.order'][0]['id'])
        invoice = order.account_move
        payments = order.payment_ids.sorted('amount')
        payment_terms = invoice.line_ids.filtered(
            lambda line: line.display_type == 'payment_term',
        )

        self.assertEqual(
            [(payment.amount, payment.is_change) for payment in payments],
            [(-10.0, True), (110.0, False)],
        )
        self.assertEqual(len(payment_terms), 1)
        self.assertEqual(payment_terms.amount_currency, 100.0)
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(order.amount_paid, 100.0)
        self.assertEqual(order.due_amount, 0.0)

        cash_statement_lines = self.env['account.bank.statement.line'].search([
            ('pos_session_id', '=', session.id),
            ('amount', '=', 100.0),
        ])
        self.assertEqual(len(cash_statement_lines), 1)

    def test_sync_partial_payment_refund_order_creates_partial_credit_note(self):
        session = self._open_session()
        sync_data = self.env['pos.order'].with_context(generate_pdf=False).sync_from_ui([{
            'name': '/',
            'pos_reference': '262-1-000103',
            'uuid': '00000000-0000-4000-8000-000000000103',
            'session_id': session.id,
            'company_id': self.company.id,
            'partner_id': self.partner.id,
            'to_invoice': True,
            'is_partial_payment': True,
            'is_refund': True,
            'state': 'paid',
            'amount_tax': -15.0,
            'amount_total': -115.0,
            'amount_paid': -40.0,
            'amount_return': 0.0,
            'lines': [Command.create({
                'product_id': self.product.id,
                'full_product_name': self.product.name,
                'qty': -1,
                'price_unit': 100.0,
                'price_subtotal': -100.0,
                'price_subtotal_incl': -115.0,
                'tax_ids': [(6, 0, self.tax_15.ids)],
            })],
            'payment_ids': [Command.create({
                'payment_method_id': self.cash_pm.id,
                'amount': -40.0,
            })],
        }])

        order = self.env['pos.order'].browse(sync_data['pos.order'][0]['id'])
        invoice = order.account_move

        self.assertEqual(order.state, 'paid')
        self.assertEqual(invoice.move_type, 'out_refund')
        self.assertEqual(invoice.payment_state, 'partial')
        self.assertEqual(invoice.amount_total, 115.0)
        self.assertEqual(invoice.amount_residual, 75.0)
        self.assertEqual(order.amount_paid, -40.0)
        self.assertEqual(order.due_amount, -75.0)

    def test_action_pos_order_paid_with_cash_rounding_only_round_cash(self):
        session = self._open_session()
        rounding = self.env['account.cash.rounding'].create({
            'name': 'Round 0.05',
            'rounding': 0.05,
            'rounding_method': 'HALF-UP',
            'profit_account_id': self.company_data['default_account_revenue'].id,
            'loss_account_id': self.company_data['default_account_expense'].id,
        })
        self.config.write({
            'cash_rounding': True,
            'only_round_cash_method': True,
            'rounding_method': rounding.id,
        })
        order = self.env['pos.order'].create({
            'name': 'Cash Rounding Partial Test',
            'company_id': self.company.id,
            'session_id': session.id,
            'config_id': self.config.id,
            'pricelist_id': self.config.pricelist_id.id,
            'is_partial_payment': True,
            'amount_tax': 0.0,
            'amount_total': 100.0,
            'amount_paid': 25.0,
            'amount_return': 0.0,
            'payment_ids': [Command.create({
                'payment_method_id': self.cash_pm.id,
                'amount': 25.0,
            })],
        })
        self.assertTrue(order.action_pos_order_paid())
        self.assertEqual(order.state, 'paid')
