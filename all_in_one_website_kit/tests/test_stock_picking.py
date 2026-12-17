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
class TestStockPicking(TransactionCase):
    """Test cases for stock picking customizations in all_in_one_website_kit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Picking Test Customer',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Picking Test Product',
            'type': 'consu',
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 3.0,
                })
            ]
        })
        cls.sale_order.action_confirm()

        cls.sale_return = cls.env['sale.return'].create({
            'order_id': cls.sale_order.id,
            'product_id': cls.product.id,
            'quantity': 1.0,
            'state': 'confirm',
        })

    def test_stock_picking_return_fields(self):
        """Test assigning and reading return fields on stock picking."""
        picking = self.sale_order.picking_ids[0]
        picking.write({
            'return_order_id': self.sale_return.id,
            'return_order_pick_id': self.sale_return.id,
            'return_order_picking': True,
        })

        self.assertEqual(picking.return_order_id, self.sale_return)
        self.assertEqual(picking.return_order_pick_id, self.sale_return)
        self.assertTrue(picking.return_order_picking)

    def test_button_validate_updates_return_state_to_done(self):
        """Test button_validate sets return order state to done when all return pickings are done."""
        picking = self.sale_order.picking_ids[0]
        picking.write({
            'return_order_pick_id': self.sale_return.id,
            'return_order_picking': True,
        })

        self.assertEqual(self.sale_return.state, 'confirm')

        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True

        picking.button_validate()

        self.assertEqual(picking.state, 'done')
        self.assertEqual(self.sale_return.state, 'done')

    def test_button_validate_multiple_pickings_partial(self):
        """Test button_validate does not mark return done if another picking is not done."""
        picking1 = self.sale_order.picking_ids[0]
        picking1.write({
            'return_order_pick_id': self.sale_return.id,
            'return_order_picking': True,
        })

        picking2 = picking1.copy({
            'return_order_pick_id': self.sale_return.id,
            'return_order_picking': True,
        })

        for move in picking1.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True

        picking1.button_validate()

        self.assertEqual(picking1.state, 'done')
        self.assertNotEqual(picking2.state, 'done')
        self.assertEqual(self.sale_return.state, 'confirm')
