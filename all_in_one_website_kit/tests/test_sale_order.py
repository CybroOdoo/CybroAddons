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
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSaleOrder(TransactionCase):
    """Test cases for Sale Order customizations in all_in_one_website_kit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'email': 'customer@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test Product',
            'list_price': 50.0,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 2.0,
                    'price_unit': 50.0,
                })
            ]
        })

    def test_comment_and_rating_fields(self):
        """Test setting and retrieving comment and rating on sale order."""
        self.assertFalse(self.sale_order.comment)
        self.assertFalse(self.sale_order.rating)

        self.sale_order.write({
            'comment': 'Fast delivery and great packaging.',
            'rating': '5',
        })

        self.assertEqual(self.sale_order.comment, 'Fast delivery and great packaging.')
        self.assertEqual(self.sale_order.rating, '5')

    def test_return_order_count_empty(self):
        """Test return order count when no return orders exist."""
        self.sale_order._compute_return_order_count()
        self.assertEqual(self.sale_order.return_order_count, 0)

    def test_return_order_count_multiple(self):
        """Test return order count computation with multiple return orders."""
        self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'quantity': 1.0,
            'reason': 'Damaged box',
        })
        self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'quantity': 1.0,
            'reason': 'Wrong item',
        })

        # Another order to verify grouping separation
        other_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
        })
        self.env['sale.return'].create({
            'order_id': other_order.id,
            'product_id': self.product.id,
            'quantity': 1.0,
            'reason': 'Defective',
        })

        self.sale_order._compute_return_order_count()
        other_order._compute_return_order_count()

        self.assertEqual(self.sale_order.return_order_count, 2)
        self.assertEqual(other_order.return_order_count, 1)

    def test_action_open_returns(self):
        """Test action_open_returns action definition and context."""
        action = self.sale_order.action_open_returns()
        self.assertEqual(action.get('domain'), [('order_id', '=', self.sale_order.id)])
        self.assertEqual(action.get('context'), {'search_default_order': 1})
