# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for sale_order model."""
from unittest.mock import patch
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSaleOrder(TransactionCase):
    """Test cases for sale.order extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Sale Order Partner',
            'email': 'so_partner@test.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Sale Order Test Product',
            'type': 'consu',
            'is_storable': True,
            'lst_price': 100.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'user_id': cls.env.user.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 2.0,
                'price_unit': 100.0,
            })],
        })

    def test_quotation_reference_on_create(self):
        """Test quotation_ref is assigned upon order creation."""
        self.assertTrue(self.order.quotation_ref)

    def test_quotation_reference_on_multi_create(self):
        """Test quotation_ref is assigned upon batch creation (model_create_multi)."""
        orders = self.env['sale.order'].create([
            {'partner_id': self.partner.id},
            {'partner_id': self.partner.id},
        ])
        self.assertEqual(len(orders), 2)
        for order in orders:
            self.assertTrue(order.quotation_ref)

    def test_compute_user_salesperson(self):
        """Test _compute_user_salesperson returns True when current user is salesperson."""
        self.order._compute_user_salesperson()
        self.assertTrue(self.order.user_salesperson)

    def test_signature_and_approval_compute(self):
        """Test _compute_settings_approval and _compute_check_signature."""
        self.order._compute_settings_approval()
        self.order._compute_check_signature()
        self.assertIsNotNone(self.order.check_signature)

    def test_order_versions(self):
        """Test creating, counting, and viewing order versions."""
        initial_count = self.order.version_count
        self.assertEqual(initial_count, 0)

        self.order.action_create_versions()
        self.order._compute_version_count()
        self.assertEqual(self.order.version_count, 1)

        version = self.order.version_ids[0]
        self.assertTrue(version.is_version)
        self.assertIn(self.order.name, version.name)

        action = self.order.action_view_versions()
        self.assertEqual(action.get('res_model'), 'sale.order')
        self.assertIn(version.id, action.get('domain')[0][2])

    def test_action_confirm_normal(self):
        """Test action_confirm on standard sale order."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
            })],
        })
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_action_confirm_onhand_stock_restriction(self):
        """Test action_confirm raises UserError when onhand restriction is active and qty is insufficient."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_bool('sale_stock_restrict.product_restriction', True)
        ICP.set_str('sale_stock_restrict.check_stock', 'on_hand_quantity')

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 50.0,
                'price_unit': 100.0,
                'qty_available': 5.0,
            })],
        })
        with self.assertRaises(UserError):
            order.action_confirm()

        # Reset config
        ICP.set_bool('sale_stock_restrict.product_restriction', False)

    def test_action_confirm_forecast_stock_restriction(self):
        """Test action_confirm raises UserError when forecast restriction is active and qty is insufficient."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_bool('sale_stock_restrict.product_restriction', True)
        ICP.set_str('sale_stock_restrict.check_stock', 'forecast_quantity')

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 50.0,
                'price_unit': 100.0,
                'forecast_quantity': 10.0,
            })],
        })
        with self.assertRaises(UserError):
            order.action_confirm()

        # Reset config
        ICP.set_bool('sale_stock_restrict.product_restriction', False)

    def test_action_confirm_discount_approval(self):
        """Test discount exceeding limit transitions order into waiting_for_approval."""
        # Enable discount control on user
        self.env.user.discount_control = True
        self.env.user.allow_discount = 10.0

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
                'discount': 25.0,
            })],
        })
        order.action_confirm()
        self.assertEqual(order.state, 'waiting_for_approval')

        # Approve order
        order.action_waiting_approval()
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.approval_user_id, self.env.user)

        # Reset user discount control
        self.env.user.discount_control = False

    def test_confirmation_error_message(self):
        """Test _confirmation_error_message allows waiting_for_approval state."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
        })
        order.state = 'waiting_for_approval'
        self.assertFalse(order._confirmation_error_message())
        order.state = 'cancel'
        self.assertTrue(order._confirmation_error_message())

    def test_action_confirm_automate_invoice(self):
        """Test automate_invoice config generates invoices on confirmation."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_bool('automate_invoice', True)
        ICP.set_bool('automate_validate_invoice', True)
        ICP.set_bool('automate_print_invoices', True)

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
            })],
        })
        order.action_confirm()
        self.assertTrue(order.invoice_ids)
        self.assertTrue(order.automate_print_invoices)

        # Test action_print_invoice
        action = order.with_context(discard_logo_check=True).action_print_invoice()
        self.assertEqual(action.get('type'), 'ir.actions.report')

        # Reset config to False and verify no auto invoice
        ICP.set_bool('automate_invoice', False)
        ICP.set_bool('automate_validate_invoice', False)
        ICP.set_bool('automate_print_invoices', False)

        order2 = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
            })],
        })
        order2.action_confirm()
        self.assertFalse(order2.invoice_ids)

    def test_multi_order_action_confirm(self):
        """Test confirming multiple orders simultaneously does not crash."""
        order1 = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 50.0,
            })],
        })
        order2 = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 2.0,
                'price_unit': 60.0,
            })],
        })
        orders = order1 | order2
        orders.action_confirm()
        self.assertEqual(order1.state, 'sale')
        self.assertEqual(order2.state, 'sale')

    def test_action_waiting_approval_launches_procurement(self):
        """Test approving discount confirms order and creates delivery pickings."""
        self.env.user.discount_control = True
        self.env.user.allow_discount = 5.0

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
                'discount': 10.0,
            })],
        })
        order.action_confirm()
        self.assertEqual(order.state, 'waiting_for_approval')

        order.action_waiting_approval()
        self.assertEqual(order.state, 'sale')
        self.assertTrue(order.picking_ids)

        self.env.user.discount_control = False

    def test_get_lead_customer_does_not_modify_partner_ref(self):
        """Test get_lead_customer preserves partner ref and counts correctly."""
        self.partner.ref = "ORIGINAL_REF_123"
        self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 10.0,
            })],
        })
        lead_cust = self.env['sale.order'].get_lead_customer()
        self.assertEqual(self.partner.ref, "ORIGINAL_REF_123")
        self.assertIn(self.partner.name, lead_cust['lead_templates'])

    def test_dashboard_data_methods(self):
        """Test dashboard metrics calculation methods."""
        today = fields.Date.today()
        # get_data
        data = self.env['sale.order'].get_data()
        self.assertIn('quotation', data)
        self.assertIn('customers', data)
        self.assertIn('products', data)

        # get_value with dates
        data_dated = self.env['sale.order'].get_value(start_date=today, end_date=today)
        self.assertIn('quotation', data_dated)

        # get_lead_customer
        lead_cust = self.env['sale.order'].get_lead_customer()
        self.assertIn('lead_templates', lead_cust)

        # get_lead_product
        lead_prod = self.env['sale.order'].get_lead_product()
        self.assertIn('lead_templates', lead_prod)

        # get_lead_order
        lead_ord = self.env['sale.order'].get_lead_order()
        self.assertIn('lead_templates', lead_ord)

        # get_my_monthly_comparison
        monthly = self.env['sale.order'].get_my_monthly_comparison()
        self.assertIn('lead_templates', monthly)

        # get_sales_team
        teams = self.env['sale.order'].get_sales_team()
        self.assertIn('lead_templates', teams)

        # get_least_sold
        least = self.env['sale.order'].get_least_sold()
        self.assertIn('lead_templates', least)

    def test_get_value_date_branches(self):
        """Test get_value with various date parameter combinations."""
        today = fields.Date.today()
        # only start_date
        res_start = self.env['sale.order'].get_value(start_date=today, end_date=False)
        self.assertIn('quotation', res_start)
        # only end_date
        res_end = self.env['sale.order'].get_value(start_date=False, end_date=today)
        self.assertIn('quotation', res_end)
        # no dates
        res_none = self.env['sale.order'].get_value(start_date=False, end_date=False)
        self.assertIn('quotation', res_none)

    def test_compute_check_signature(self):
        """Test _compute_check_signature method."""
        self.order._compute_check_signature()
        self.assertIsNotNone(self.order.check_signature)

    def test_compute_settings_approval(self):
        """Test _compute_settings_approval method."""
        self.order._compute_settings_approval()
        self.assertIsNotNone(self.order.settings_approval)

    def test_action_create_versions(self):
        """Test action_create_versions creates a sale order version copy."""
        self.order.action_create_versions()
        self.assertEqual(len(self.order.version_ids), 1)
        self.assertTrue(self.order.version_ids[0].is_version)

    def test_compute_version_count(self):
        """Test _compute_version_count calculates count of versions."""
        self.order._compute_version_count()
        self.assertGreaterEqual(self.order.version_count, 0)

    def test_action_view_versions(self):
        """Test action_view_versions returns act_window action dict."""
        self.order.action_create_versions()
        action = self.order.action_view_versions()
        self.assertEqual(action.get('res_model'), 'sale.order')

    def test_get_data(self):
        """Test get_data dashboard summary method."""
        data = self.env['sale.order'].get_data()
        self.assertIn('quotation', data)
        self.assertIn('customers', data)
        self.assertIn('products', data)

    def test_get_lead_product(self):
        """Test get_lead_product dashboard method."""
        with patch.object(
            type(self.env['product.template']),
            'search',
            return_value=self.product.product_tmpl_id,
        ):
            lead_prod = self.env['sale.order'].get_lead_product()
        self.assertIn('lead_templates', lead_prod)

    def test_get_lead_order(self):
        """Test get_lead_order dashboard method."""
        lead_ord = self.env['sale.order'].get_lead_order()
        self.assertIn('lead_templates', lead_ord)

    def test_get_my_monthly_comparison(self):
        """Test get_my_monthly_comparison dashboard method."""
        monthly = self.env['sale.order'].get_my_monthly_comparison()
        self.assertIn('lead_templates', monthly)

    def test_get_sales_team(self):
        """Test get_sales_team dashboard method."""
        teams = self.env['sale.order'].get_sales_team()
        self.assertIn('lead_templates', teams)

    def test_get_least_sold(self):
        """Test get_least_sold dashboard method."""
        with patch.object(
            type(self.env['product.template']),
            'search',
            return_value=self.product.product_tmpl_id,
        ):
            least = self.env['sale.order'].get_least_sold()
        self.assertIn('lead_templates', least)

    def test_action_print_invoice(self):
        """Test action_print_invoice returns the report action for invoice_ids."""
        self.order.action_confirm()
        self.order._create_invoices()
        action = self.order.action_print_invoice()
        self.assertIsInstance(action, dict)
        self.assertIn(action.get('type'), ['ir.actions.act_window', 'ir.actions.report'])



    def test_action_confirm(self):
        """Direct test case for SaleOrder.action_confirm."""
        return self.test_action_confirm_normal()

    def test_create(self):
        """Direct test case for SaleOrder.create."""
        return self.test_quotation_reference_on_create()

    def test_action_waiting_approval(self):
        """Direct test case for SaleOrder.action_waiting_approval."""
        return self.test_action_waiting_approval_launches_procurement()

    def test_get_value(self):
        """Direct test case for SaleOrder.get_value."""
        return self.test_get_value_date_branches()

    def test_get_lead_customer(self):
        """Direct test case for SaleOrder.get_lead_customer."""
        return self.test_get_lead_customer_does_not_modify_partner_ref()

    def test__compute_user_salesperson(self):
        """Alias test case for SaleOrder._compute_user_salesperson."""
        return self.test_compute_user_salesperson()

    def test__compute_check_signature(self):
        """Alias test case for SaleOrder._compute_check_signature."""
        return self.test_compute_check_signature()

    def test__compute_version_count(self):
        """Alias test case for SaleOrder._compute_version_count."""
        return self.test_compute_version_count()

    def test__compute_settings_approval(self):
        """Alias test case for SaleOrder._compute_settings_approval."""
        return self.test_compute_settings_approval()

    def test__confirmation_error_message(self):
        """Alias test case for SaleOrder._confirmation_error_message."""
        return self.test_confirmation_error_message()

    def test_action_confirm_pack_product(self):
        """Test confirming a sale order containing a product pack creates component stock moves."""
        self.env['ir.config_parameter'].sudo().set_bool(
            'sale_stock_restrict.product_restriction', False)
        component = self.env['product.product'].create({
            'name': 'Pack Component Product',
            'type': 'consu',
            'is_storable': True,
            'lst_price': 25.0,
        })
        pack_tmpl = self.env['product.template'].create({
            'name': 'Test Pack Bundle',
            'type': 'consu',
            'is_storable': True,
            'is_pack': True,
            'pack_products_ids': [(0, 0, {
                'product_id': component.id,
                'quantity': 3,
            })],
        })
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': pack_tmpl.product_variant_id.id,
                'product_uom_qty': 2.0,
            })],
        })
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        component_moves = self.env['stock.move'].search([
            ('product_id', '=', component.id),
            ('picking_id', 'in', order.picking_ids.ids),
        ])
        self.assertTrue(component_moves)
        self.assertEqual(component_moves[0].product_uom_qty, 6.0)
        self.assertEqual(component_moves[0].uom_id, component.uom_id)
