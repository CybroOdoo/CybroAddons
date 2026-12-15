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
"""Test suite for product_sale_order_history wizard model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestProductSaleOrderHistory(TransactionCase):
    """Test cases for product.sale.order.history and product.sale.history.line models."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'History Partner'})
        cls.product = cls.env['product.product'].create({
            'name': 'History Test Product',
            'type': 'consu',
            'lst_price': 150.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 4.0,
                'price_unit': 150.0,
            })],
        })
        cls.wizard = cls.env['product.sale.order.history'].create({
            'product_id': cls.product.id,
            'product_sale_history_ids': [(0, 0, {
                'sale_order_id': cls.order.id,
                'history_price': '150.0',
                'history_qty': 4.0,
                'history_total': 600.0,
            })],
        })

    def test_product_sale_order_history_creation(self):
        """Test creation and fields of product.sale.order.history wizard."""
        self.assertEqual(self.wizard.product_id, self.product)
        self.assertEqual(len(self.wizard.product_sale_history_ids), 1)

        line = self.wizard.product_sale_history_ids[0]
        self.assertEqual(line.sale_order_id, self.order)
        self.assertEqual(line.history_price, '150.0')
        self.assertEqual(line.history_qty, 4.0)
        self.assertEqual(line.history_total, 600.0)
