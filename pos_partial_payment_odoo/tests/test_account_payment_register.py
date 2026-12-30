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
from odoo import Command

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class TestAccountPaymentRegister(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.env.user.group_ids += cls.env.ref('point_of_sale.group_pos_manager')

        cls.bank_journal = cls.env['account.journal'].create({
            'name': 'Bank Test Register',
            'type': 'bank',
            'company_id': cls.company.id,
            'code': 'BNKR',
            'sequence': 11,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'Cash Test Register',
            'type': 'cash',
            'company_id': cls.company.id,
            'code': 'CSHR',
            'sequence': 12,
            'profit_account_id': cls.company_data['default_account_revenue'].id,
            'loss_account_id': cls.company_data['default_account_expense'].id,
        })
        cls.sale_journal = cls.env['account.journal'].create({
            'name': 'POS Sale Register',
            'type': 'sale',
            'company_id': cls.company.id,
            'code': 'POSR',
            'sequence': 13,
        })
        cls.cash_pm = cls.env['pos.payment.method'].create({
            'name': 'Cash',
            'type': 'cash',
            'journal_id': cls.cash_journal.id,
            'company_id': cls.company.id,
        })
        cls.config = cls.env['pos.config'].create({
            'name': 'Partial Payment Register Config',
            'company_id': cls.company.id,
            'journal_id': cls.sale_journal.id,
            'partial_payment': True,
            'payment_method_ids': [(6, 0, cls.cash_pm.ids)],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Partial Payment Product',
            'list_price': 100.0,
            'available_in_pos': True,
            'taxes_id': [(5, 0, 0)],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Partial Customer'})

    def test_action_create_payments_updates_and_clears_partial_payment(self):
        self.config.open_ui()
        session = self.config.current_session_id
        session.set_opening_control(0, '')

        sync_data = self.env['pos.order'].with_context(generate_pdf=False).sync_from_ui([{
            'name': '/',
            'pos_reference': '262-1-000501',
            'uuid': '00000000-0000-4000-8000-000000000501',
            'session_id': session.id,
            'company_id': self.company.id,
            'partner_id': self.partner.id,
            'to_invoice': True,
            'is_partial_payment': True,
            'state': 'paid',
            'amount_tax': 0.0,
            'amount_total': 100.0,
            'amount_paid': 40.0,
            'amount_return': 0.0,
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
                'amount': 40.0,
            })],
        }])
        order = self.env['pos.order'].browse(sync_data['pos.order'][0]['id'])
        invoice = order.account_move
        self.assertTrue(order.is_partial_payment)
        self.assertEqual(invoice.amount_residual, 60.0)

        # Register another partial payment of 25 -> order stays partial with 35 due
        wizard_partial = self.env['account.payment.register'].with_context(
            active_model='account.move',
            active_ids=invoice.ids,
        ).create({
            'journal_id': self.bank_journal.id,
            'amount': 25.0,
        })
        wizard_partial.action_create_payments()

        self.assertEqual(invoice.amount_residual, 35.0)
        self.assertEqual(order.amount_paid, 65.0)
        self.assertEqual(order.due_amount, 35.0)
        self.assertTrue(order.is_partial_payment)

        # Register remaining 35 -> invoice paid and partial flag cleared
        wizard_final = self.env['account.payment.register'].with_context(
            active_model='account.move',
            active_ids=invoice.ids,
        ).create({
            'journal_id': self.bank_journal.id,
            'amount': 35.0,
        })
        wizard_final.action_create_payments()

        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(order.amount_paid, 100.0)
        self.assertEqual(order.due_amount, 0.0)
        self.assertFalse(order.is_partial_payment)
