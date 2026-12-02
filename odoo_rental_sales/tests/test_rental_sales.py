# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AFFERO v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import base64
from datetime import timedelta
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRentalSales(TransactionCase):
    """Test cases covering Odoo Rental Sales module features."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Rental Test Customer',
            'email': 'rental_customer@test.com',
        })
        cls.rental_category = cls.env['rental.product.category'].create({
            'name': 'Heavy Equipment',
        })
        cls.rental_agreement = cls.env['rental.product.agreement'].create({
            'name': 'Standard Rental Terms',
            'sequence': 1,
            'description': 'Standard agreement terms for rental products.',
        })
        cls.rental_product = cls.env['product.product'].create({
            'name': 'Generator 5000W',
            'rental': True,
            'rental_category_id': cls.rental_category.id,
            'product_agreement_id': cls.rental_agreement.id,
            'security_amount': 250.0,
            'lst_price': 50.0,
        })
        cls.rental_uom = cls.env['uom.uom'].create({
            'name': 'Rental Day',
            'is_rental': True,
        })

    def test_01_rental_product_configuration(self):
        """Test rental attributes on product.product."""
        self.assertTrue(self.rental_product.rental)
        self.assertEqual(self.rental_product.rental_category_id, self.rental_category)
        self.assertEqual(self.rental_product.product_agreement_id, self.rental_agreement)
        self.assertEqual(self.rental_product.security_amount, 250.0)
        self.assertTrue(self.rental_uom.is_rental)

    def test_02_rental_product_category_action(self):
        """Test viewing products under rental category."""
        action = self.rental_category.action_view_rental_products()
        self.assertEqual(action.get('res_model'), 'product.product')
        self.assertIn(('rental_category_id', '=', self.rental_category.id), action.get('domain', []))

    def test_03_rental_product_wizard(self):
        """Test adding a rental product via wizard to a sale order."""
        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
        })
        wizard = self.env['rental.product'].with_context(active_id=sale_order.id).create({
            'rental_product_id': self.rental_product.id,
            'qty': 3.0,
        })
        self.assertEqual(wizard.unit_price, 50.0)
        wizard.add_rental_product()

        line = sale_order.order_line.filtered(
            lambda order_line: order_line.product_id == self.rental_product)
        self.assertTrue(line, "Order line should have been created by the wizard.")
        self.assertEqual(line.product_uom_qty, 3.0)

    def test_04_sale_order_confirmation_and_contract_creation(self):
        """Test sale order confirmation generates a rental contract."""
        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.rental_product.id,
                    'product_uom_qty': 2.0,
                    'price_unit': 50.0,
                })
            ]
        })
        self.assertEqual(sale_order.rental_status, 'new')
        line = sale_order.order_line[0]
        self.assertTrue(line.rental, "Line should be identified as rental.")

        sale_order.action_confirm()

        self.assertEqual(sale_order.rental_status, 'confirmed')
        self.assertTrue(line.is_rental)
        self.assertEqual(line.rental_status, 'confirmed')
        self.assertEqual(len(line.rental_contract_ids), 1)

        contract = line.rental_contract_ids[0]
        self.assertEqual(contract.partner_id, self.partner)
        self.assertEqual(contract.product_id, self.rental_product)
        self.assertEqual(contract.qty, 2.0)
        self.assertEqual(contract.unit_price, 50.0)
        self.assertEqual(contract.sale_order_id, sale_order)
        self.assertEqual(contract.rental_order_id, line)
        self.assertNotEqual(contract.reference_no, 'New')

        # Confirming again is refused and must not create duplicate contracts
        with self.assertRaises(UserError):
            sale_order.action_confirm()
        self.assertEqual(len(line.rental_contract_ids), 1)

    def test_05_rental_contract_actions_and_expiration(self):
        """Test contract state transitions and expiration scheduler."""
        now = fields.Datetime.now()
        contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'qty': 1.0,
            'unit_price': 50.0,
            'date_start': now,
            'date_end': now + relativedelta(months=1),
        })
        self.assertEqual(contract.contract_status, 'new')
        self.assertTrue(contract.reference_no.startswith('ROC'))

        # Test confirm, cancel and reset
        contract.action_confirm_contract()
        self.assertEqual(contract.contract_status, 'confirmed')

        contract.action_cancel_contract()
        self.assertEqual(contract.contract_status, 'cancel')

        contract.action_reset_contract()
        self.assertEqual(contract.contract_status, 'new')

        # Test onchange start/end date validation
        with self.assertRaises(ValidationError):
            contract.write({
                'date_start': now + timedelta(days=10),
                'date_end': now,
            })

        # Test expiration scheduler
        contract.date_start = now - relativedelta(months=2)
        contract.date_end = now - relativedelta(months=1)
        contract.contract_status = 'confirmed'
        self.env['rental.order.contract']._contract_expiration()
        self.assertEqual(contract.contract_status, 'expired')

    def test_11_rental_product_wizard_without_active_order(self):
        """Test the wizard refuses to run without an active sale order."""
        wizard = self.env['rental.product'].create({
            'rental_product_id': self.rental_product.id,
        })
        with self.assertRaises(UserError):
            wizard.add_rental_product()

    def test_07_sale_order_no_rental_lines(self):
        """Test that action_confirm on a non-rental order does not create contracts."""
        non_rental_product = self.env['product.product'].create({
            'name': 'Regular Widget',
            'rental': False,
        })
        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': non_rental_product.id,
                    'product_uom_qty': 1.0,
                    'price_unit': 10.0,
                })
            ]
        })
        sale_order.action_confirm()
        # rental_status should remain 'new' since no rental lines exist
        self.assertEqual(sale_order.rental_status, 'new')
        self.assertEqual(self.env['rental.order.contract'].search_count(
            [('sale_order_id', '=', sale_order.id)]), 0)

    def test_08_rental_product_agreement_file(self):
        """Test rental product agreement with binary file field."""
        agreement = self.env['rental.product.agreement'].create({
            'name': 'Premium Agreement',
            'sequence': 2,
            'description': 'Premium rental terms',
            'agreement_file': base64.b64encode(b'dummy pdf content').decode(),
        })
        self.assertTrue(agreement.agreement_file)
        self.assertEqual(agreement.name, 'Premium Agreement')

    def test_09_contract_expiration_skips_already_expired(self):
        """Test that _contract_expiration does not re-process expired/cancelled contracts."""
        now = fields.Datetime.now()
        expired_contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'qty': 1.0,
            'unit_price': 30.0,
            'date_start': now - relativedelta(months=3),
            'date_end': now - relativedelta(months=2),
            'contract_status': 'expired',
        })
        cancelled_contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'qty': 1.0,
            'unit_price': 30.0,
            'date_start': now - relativedelta(months=3),
            'date_end': now - relativedelta(months=2),
            'contract_status': 'cancel',
        })
        self.env['rental.order.contract']._contract_expiration()
        # Already expired/cancelled contracts remain unchanged
        self.assertEqual(expired_contract.contract_status, 'expired')
        self.assertEqual(cancelled_contract.contract_status, 'cancel')

    def test_10_rental_product_category_no_products(self):
        """Test action_view_rental_products with an empty category."""
        empty_category = self.env['rental.product.category'].create({
            'name': 'Empty Category',
        })
        action = empty_category.action_view_rental_products()
        self.assertEqual(action['res_model'], 'product.product')
        self.assertIn(('rental_category_id', '=', empty_category.id), action['domain'])

    def test_06_sale_order_line_renewal_and_computes(self):
        """Test contract renewal from sale order line."""
        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.rental_product.id,
                    'product_uom_qty': 1.0,
                    'price_unit': 60.0,
                })
            ]
        })
        sale_order.action_confirm()
        line = sale_order.order_line[0]

        # Verify computed contract fields
        self.assertTrue(line.initial_contract_id)
        self.assertTrue(line.current_contract_id)
        self.assertEqual(line.reference_no[:2], 'RO')

        # Test line button transitions
        line.action_cancel_rental()
        self.assertEqual(line.rental_status, 'cancel')
        line.action_confirm_rental()
        self.assertEqual(line.rental_status, 'confirmed')

        # Test contract renewal
        action = line.action_renew_contract()
        self.assertEqual(action.get('res_model'), 'rental.order.contract')
        self.assertEqual(len(line.rental_contract_ids), 2)

        renewed_contract = self.env['rental.order.contract'].browse(action['res_id'])
        initial_contract = line.initial_contract_id
        self.assertEqual(renewed_contract.date_start, initial_contract.date_end)
