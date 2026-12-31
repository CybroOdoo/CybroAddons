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
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.odoo_rental_sales import pre_init_hook


@tagged('post_install', '-at_install')
class TestOdooRentalSales(TransactionCase):
    """Test suite for Odoo Rental Sales module."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Rental Test Customer',
        })
        cls.rental_category = cls.env['rental.product.category'].create({
            'name': 'Heavy Equipment',
        })
        cls.rental_agreement = cls.env['rental.product.agreement'].create({
            'name': 'Standard Rental Agreement',
            'sequence': 1,
            'description': 'Standard terms and conditions.',
        })
        cls.rental_product = cls.env['product.product'].with_context(
            default_rental=True,
        ).create({
            'name': 'Rental Drill',
            'list_price': 100.0,
            'category_id': cls.rental_category.id,
            'product_agreement_id': cls.rental_agreement.id,
            'security_amount': 50.0,
        })
        cls.normal_product = cls.env['product.product'].create({
            'name': 'Regular Screw',
            'list_price': 5.0,
        })

    def _create_sale_order(self, product, qty=2.0, price_unit=None):
        line_vals = {
            'product_id': product.id,
            'product_uom_qty': qty,
        }
        if price_unit is not None:
            line_vals['price_unit'] = price_unit
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, line_vals)],
        })

    def test_01_product_default_rental_context(self):
        """Product rental flag defaults to True only with default_rental context."""
        self.assertTrue(self.rental_product.rental)
        self.assertFalse(self.normal_product.rental)

    def test_02_sale_order_confirm_creates_contract(self):
        """Confirming a sale order with a rental product creates one contract."""
        order = self._create_sale_order(self.rental_product, qty=3.0)
        line = order.order_line
        self.assertTrue(line.reference_no.startswith('RO'))
        self.assertEqual(order.rental_status, 'new')
        self.assertEqual(line.rental_status, 'new')
        self.assertFalse(line.is_rental)
        self.assertFalse(line.rental_contract_ids)

        order.action_confirm()

        self.assertEqual(order.rental_status, 'confirmed')
        self.assertTrue(line.is_rental)
        self.assertEqual(line.rental_status, 'confirmed')
        self.assertEqual(len(line.rental_contract_ids), 1)

        contract = line.rental_contract_ids
        self.assertTrue(contract.reference_no.startswith('ROC'))
        self.assertEqual(contract.partner_id, self.partner)
        self.assertEqual(contract.product_id, self.rental_product)
        self.assertEqual(contract.qty, 3.0)
        self.assertEqual(contract.unit_price, line.price_unit)
        self.assertEqual(contract.sale_order_id, order)
        self.assertEqual(contract.rental_order_id, line)
        self.assertEqual(contract.contract_status, 'new')
        self.assertTrue(contract.date_start)
        self.assertTrue(contract.date_end)
        self.assertGreater(contract.date_end, contract.date_start)

        # Cancelling, resetting to draft, and re-confirming should not duplicate
        order.action_cancel()
        order.action_draft()
        order.action_confirm()
        self.assertEqual(len(line.rental_contract_ids), 1)

    def test_03_non_rental_order_creates_no_contract(self):
        """Confirming a sale order without rental products creates no contract."""
        order = self._create_sale_order(self.normal_product, qty=1.0)
        order.action_confirm()

        self.assertEqual(order.rental_status, 'new')
        self.assertFalse(order.order_line.is_rental)
        self.assertFalse(order.order_line.rental_contract_ids)

    def test_04_contract_status_transitions(self):
        """Contract confirm, cancel, and reset actions update contract_status."""
        order = self._create_sale_order(self.rental_product)
        order.action_confirm()
        contract = order.order_line.rental_contract_ids

        self.assertEqual(contract.contract_status, 'new')
        contract.action_confirm_contract()
        self.assertEqual(contract.contract_status, 'confirmed')
        contract.action_cancel_contract()
        self.assertEqual(contract.contract_status, 'cancel')
        contract.action_reset_contract()
        self.assertEqual(contract.contract_status, 'new')

    def test_05_contract_date_validation(self):
        """Onchange raises UserError when contract start date is after end date."""
        now = fields.Datetime.now()
        contract = self.env['rental.order.contract'].new({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now + timedelta(days=5),
            'date_end': now,
        })
        with self.assertRaises(UserError):
            contract._onchange_date_start()

    def test_06_contract_expiration_cron(self):
        """Expiration method expires only non-cancelled contracts with past end date."""
        now = fields.Datetime.now()
        past_contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now - timedelta(days=40),
            'date_end': now - timedelta(days=10),
            'contract_status': 'confirmed',
        })
        future_contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now - timedelta(days=1),
            'date_end': now + timedelta(days=20),
            'contract_status': 'confirmed',
        })
        cancelled_contract = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now - timedelta(days=40),
            'date_end': now - timedelta(days=10),
            'contract_status': 'cancel',
        })

        self.env['rental.order.contract']._contract_expiration()

        self.assertEqual(past_contract.contract_status, 'expired')
        self.assertEqual(future_contract.contract_status, 'confirmed')
        self.assertEqual(cancelled_contract.contract_status, 'cancel')

    def test_07_renew_contract_and_compute_contracts(self):
        """Renewing creates a sequential contract and updates computed contract fields."""
        order = self._create_sale_order(self.rental_product, qty=2.0)
        order.action_confirm()
        line = order.order_line
        initial = line.rental_contract_ids
        duration = initial.date_end - initial.date_start

        action = line.action_renew_contract()
        self.assertEqual(action['res_model'], 'rental.order.contract')
        self.assertEqual(action['target'], 'new')

        renewed = self.env['rental.order.contract'].browse(action['res_id'])
        self.assertNotEqual(renewed, initial)
        self.assertEqual(len(line.rental_contract_ids), 2)
        self.assertEqual(renewed.date_start, initial.date_end)
        self.assertEqual(renewed.date_end - renewed.date_start, duration)
        self.assertEqual(renewed.partner_id, initial.partner_id)
        self.assertEqual(renewed.product_id, initial.product_id)
        self.assertEqual(renewed.qty, initial.qty)
        self.assertEqual(renewed.unit_price, initial.unit_price)

        line._compute_contracts()
        self.assertEqual(line.initial_contract_id, initial)
        self.assertEqual(line.current_contract_id, initial)
        self.assertEqual(line.last_renewal_time, initial.date_end)

    def test_08_sale_order_line_status_actions(self):
        """Line confirm and cancel actions update rental_status."""
        order = self._create_sale_order(self.rental_product)
        line = order.order_line
        line.action_confirm()
        self.assertEqual(line.rental_status, 'confirmed')
        line.action_cancel()
        self.assertEqual(line.rental_status, 'cancel')

    def test_09_rental_product_wizard(self):
        """Wizard adds a rental product line to the active sale order."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
        })
        wizard = self.env['rental.product'].with_context(
            active_id=order.id,
        ).create({
            'rental_product_id': self.rental_product.id,
            'qty': 4.0,
        })
        wizard.add_rental_product()

        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(order.order_line.product_id, self.rental_product)
        self.assertEqual(order.order_line.product_uom_qty, 4.0)

    def test_10_rental_category_and_uom(self):
        """Rental product category action and UoM rental flag work as expected."""
        action = self.rental_category.action_view_rental_products()
        self.assertEqual(action['res_model'], 'product.product')
        self.assertEqual(action['view_mode'], 'list')
        self.assertEqual(action['domain'], [('category_id', '=', self.rental_category.id)])

        uom = self.env['uom.uom'].create({
            'name': 'Rental Month',
            'is_rental': True,
        })
        self.assertTrue(uom.is_rental)

    def test_11_pre_init_hook_blocks_enterprise(self):
        """pre_init_hook raises UserError when running on Odoo Enterprise."""
        with patch('odoo.addons.odoo_rental_sales.release.version_info', (19, 0, 0, 'final', 0, 'e')):
            with self.assertRaises(UserError):
                pre_init_hook(self.env)

    def test_12_sale_order_line_date_validation(self):
        """Onchange raises UserError when initial or current start is after end."""
        now = fields.Datetime.now()
        # Invalid initial_start > initial_end
        bad_initial = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now + timedelta(days=5),
            'date_end': now,
        })
        line_initial = self.env['sale.order.line'].new({
            'initial_contract_id': bad_initial.id,
            'initial_start': now + timedelta(days=5),
            'initial_end': now,
        })
        with self.assertRaises(UserError):
            line_initial._onchange_initial_start()

        # Invalid current_start > current_end
        bad_current = self.env['rental.order.contract'].create({
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
            'date_start': now + timedelta(days=15),
            'date_end': now,
        })
        line_current = self.env['sale.order.line'].new({
            'current_contract_id': bad_current.id,
            'current_start': now + timedelta(days=15),
            'current_end': now,
        })
        with self.assertRaises(UserError):
            line_current._onchange_initial_start()

    def test_13_renew_contract_fallback_paths(self):
        """Renewing without an active end date falls back to a 1-month renewal."""
        order = self._create_sale_order(self.rental_product, qty=1.0)
        line = order.order_line

        # Case 1: no existing contracts at all
        action = line.action_renew_contract()
        renewed_empty = self.env['rental.order.contract'].browse(action['res_id'])
        self.assertEqual(renewed_empty.product_id, self.rental_product)
        self.assertEqual(renewed_empty.partner_id, self.partner)
        self.assertGreater(renewed_empty.date_end, renewed_empty.date_start)

        # Case 2: only cancelled contract without date_end
        renewed_empty.write({
            'contract_status': 'cancel',
            'date_end': False,
        })
        action2 = line.action_renew_contract()
        renewed_fallback = self.env['rental.order.contract'].browse(action2['res_id'])
        self.assertEqual(renewed_fallback.product_id, self.rental_product)
        self.assertGreater(renewed_fallback.date_end, renewed_fallback.date_start)

    def test_14_explicit_references_and_contract_create(self):
        """Explicit reference numbers are preserved on create."""
        contract = self.env['rental.order.contract'].create({
            'reference_no': 'ROC-CUSTOM-1',
            'partner_id': self.partner.id,
            'product_id': self.rental_product.id,
        })
        self.assertEqual(contract.reference_no, 'ROC-CUSTOM-1')

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'reference_no': 'RO-CUSTOM-1',
                'product_id': self.rental_product.id,
                'product_uom_qty': 1.0,
            })],
        })
        self.assertEqual(order.order_line.reference_no, 'RO-CUSTOM-1')
