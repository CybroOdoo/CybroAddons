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
"""Test suite for product_product model."""
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestProductProduct(TransactionCase):
    """Test cases for product.product extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Test Product'})
        cls.product = cls.env['product.product'].create({
            'name': 'Sales Kit Test Product',
            'type': 'consu',
            'lst_price': 120.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
        })

    def test_action_sale_product_prices_no_history(self):
        """Test action_sale_product_prices raises UserError when no sale history exists."""
        with self.assertRaises(UserError):
            self.product.action_sale_product_prices()

    def test_action_sale_product_prices_with_history(self):
        """Test action_sale_product_prices returns window action when history exists."""
        self.env['sale.order.line'].create({
            'order_id': self.order.id,
            'product_id': self.product.id,
            'product_uom_qty': 2.0,
            'price_unit': 120.0,
        })
        self.product.order_partner_id = self.partner.id
        action = self.product.action_sale_product_prices()
        self.assertEqual(action.get('type'), 'ir.actions.act_window')
        self.assertEqual(action.get('res_model'), 'sale.order.line')

        # Test without partner
        self.product.order_partner_id = False
        action_no_partner = self.product.action_sale_product_prices()
        self.assertEqual(action_no_partner.get('type'), 'ir.actions.act_window')

    def test_action_add_quotation_new_line(self):
        """Test action_add_quotation creates a new line in the sale order."""
        new_product = self.env['product.product'].create({
            'name': 'Catalog Add Product',
            'type': 'consu',
            'lst_price': 50.0,
        })
        new_product.with_context(order_id=self.order.id).action_add_quotation()

        line = self.env['sale.order.line'].search([
            ('order_id', '=', self.order.id),
            ('product_id', '=', new_product.id)
        ])
        self.assertTrue(line)
        self.assertEqual(line.product_uom_qty, 1.0)

    def test_action_add_quotation_existing_line(self):
        """Test action_add_quotation increments quantity when line already exists."""
        existing_line = self.env['sale.order.line'].create({
            'order_id': self.order.id,
            'product_id': self.product.id,
            'product_uom_qty': 1.0,
        })
        self.product.with_context(order_id=self.order.id).action_add_quotation()
        self.assertEqual(existing_line.product_uom_qty, 2.0)

    def test_action_sale_product_prices(self):
        """Direct test case for ProductProduct.action_sale_product_prices."""
        return self.test_action_sale_product_prices_with_history()

    def test_action_add_quotation(self):
        """Direct test case for ProductProduct.action_add_quotation."""
        return self.test_action_add_quotation_new_line()
