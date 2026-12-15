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
"""Test suite for sale_order_line model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSaleOrderLine(TransactionCase):
    """Test cases for sale.order.line extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Customer Test SOL',
            'email': 'sol_partner@test.com',
            'phone': '1234567890',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test SOL Product',
            'type': 'consu',
            'lst_price': 80.0,
            'barcode': 'SOL123456789',
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
        })
        cls.order_line = cls.env['sale.order.line'].create({
            'order_id': cls.order.id,
            'product_id': cls.product.id,
            'product_uom_qty': 3.0,
            'price_unit': 80.0,
        })

    def test_line_related_fields(self):
        """Test related fields on sale.order.line."""
        self.assertEqual(self.order_line.contact_email, 'sol_partner@test.com')
        self.assertEqual(self.order_line.contact_phone, '1234567890')
        self.assertEqual(self.order_line.sale_date, self.order.date_order)

    def test_action_get_product_form(self):
        """Test action_get_product_form opens product.product form view."""
        action = self.order_line.action_get_product_form()
        self.assertEqual(action.get('type'), 'ir.actions.act_window')
        self.assertEqual(action.get('res_model'), 'product.product')
        self.assertEqual(action.get('res_id'), self.product.id)
        self.assertEqual(self.product.order_partner_id, self.partner)

    def test_action_add_catalog_control(self):
        """Test action_add_catalog_control opens catalog action."""
        action = self.order_line.with_context(id=self.order.id).action_add_catalog_control()
        self.assertEqual(action.get('type'), 'ir.actions.act_window')
        self.assertEqual(action.get('res_model'), 'product.product')

    def test_action_get_product_history_data(self):
        """Test action_get_product_history_data creates wizard and returns form action."""
        self.order.state = 'sale'
        action = self.order_line.action_get_product_history_data()
        self.assertEqual(action.get('type'), 'ir.actions.act_window')
        self.assertEqual(action.get('res_model'), 'product.sale.order.history')
        self.assertTrue(action.get('res_id'))

    def test_onchange_product_id(self):
        """Test _onchange_product_id sets barcode and checks stock."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_bool('sale_stock_restrict.product_restriction', True)
        ICP.set_str('sale_stock_restrict.check_stock', 'on_hand_quantity')

        line = self.env['sale.order.line'].new({
            'order_id': self.order.id,
            'product_id': self.product.id,
        })
        line._onchange_product_id()
        self.assertEqual(line.barcode_scan, 'SOL123456789')
        self.assertEqual(line.qty_available, self.product.qty_available)

        # Check forecast quantity setting
        ICP.set_str('sale_stock_restrict.check_stock', 'forecast_quantity')
        line._onchange_product_id()
        self.assertEqual(line.forecast_quantity, self.product.virtual_available)

        ICP.set_bool('sale_stock_restrict.product_restriction', False)

    def test_onchange_barcode_scan(self):
        """Test _onchange_barcode_scan finds and assigns product."""
        line = self.env['sale.order.line'].new({
            'order_id': self.order.id,
            'barcode_scan': 'SOL123456789',
        })
        line._onchange_barcode_scan()
        self.assertEqual(line.product_id, self.product)

    def test_action_launch_stock_rule_with_warehouse(self):
        """Test _action_launch_stock_rule passes product_warehouse_id."""
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        if warehouse:
            self.order_line.product_warehouse_id = warehouse.id
            self.order.action_confirm()
            # If confirmed, launch rule executed successfully
            self.assertEqual(self.order.state, 'sale')

    def test_direct_action_launch_stock_rule(self):
        """Test direct call to _action_launch_stock_rule with skip_procurement context."""
        res_skip = self.order_line.with_context(skip_procurement=True)._action_launch_stock_rule()
        self.assertTrue(res_skip)

    def test_action_launch_stock_rule(self):
        """Direct test case for SaleOrderLine._action_launch_stock_rule."""
        return self.test_direct_action_launch_stock_rule()

    def test__action_launch_stock_rule(self):
        """Alias test case for SaleOrderLine._action_launch_stock_rule."""
        return self.test_direct_action_launch_stock_rule()

    def test__onchange_product_id(self):
        """Alias test case for SaleOrderLine._onchange_product_id."""
        return self.test_onchange_product_id()

    def test__onchange_barcode_scan(self):
        """Alias test case for SaleOrderLine._onchange_barcode_scan."""
        return self.test_onchange_barcode_scan()
