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
class TestSaleReturn(TransactionCase):
    """Test cases for Sale Return model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Customer Test Return',
            'email': 'return_customer@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test Return Product',
            'type': 'consu',
            'list_price': 100.0,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 5.0,
                    'price_unit': 100.0,
                })
            ]
        })
        cls.sale_order.action_confirm()

        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.env.company.id)
        ], limit=1)

    def test_create_sale_return_defaults(self):
        """Test default values on sale return creation."""
        sale_return = self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'quantity': 2.0,
            'reason': 'Customer requested refund',
        })

        self.assertTrue(sale_return.name)
        self.assertEqual(sale_return.state, 'draft')
        self.assertTrue(sale_return.active)
        self.assertEqual(sale_return.product_tmpl_id, self.product.product_tmpl_id)
        self.assertEqual(sale_return.quantity, 2.0)
        self.assertEqual(sale_return.reason, 'Customer requested refund')

    def test_compute_access_url(self):
        """Test computing access_url for portal."""
        sale_return = self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'quantity': 1.0,
        })
        sale_return._compute_access_url()
        self.assertEqual(sale_return.access_url, f'/my/return_orders/{sale_return.id}')

    def test_get_report_base_filename(self):
        """Test report base filename generation."""
        sale_return = self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'quantity': 1.0,
        })
        filename = sale_return._get_report_base_filename()
        self.assertEqual(filename, f'Sale Return - {sale_return.name}')

    def test_return_confirm_without_moves(self):
        """Test return_confirm when no matching stock moves exist."""
        order_without_delivery = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 1.0,
                })
            ]
        })
        sale_return = self.env['sale.return'].create({
            'order_id': order_without_delivery.id,
            'product_id': self.product.id,
            'quantity': 1.0,
        })
        res = sale_return.return_confirm()
        self.assertFalse(res)
        self.assertEqual(sale_return.state, 'draft')

    def test_return_confirm_and_cancel_with_delivery(self):
        """Test return_confirm creating return picking and return_cancel cancelling pickings."""
        out_picking = self.sale_order.picking_ids
        self.assertTrue(out_picking, "Delivery picking should exist after order confirmation")

        # Ensure return picking type is configured
        picking_type = out_picking[0].picking_type_id
        if not picking_type.return_picking_type_id:
            in_picking_type = self.warehouse.in_type_id or picking_type
            picking_type.return_picking_type_id = in_picking_type

        sale_return = self.env['sale.return'].create({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'partner_id': self.partner.id,
            'quantity': 2.0,
            'reason': 'Damaged in transit',
            'source_pick_ids': [(6, 0, out_picking.ids)],
        })

        return_picking = sale_return.return_confirm()
        self.assertTrue(return_picking)
        self.assertEqual(sale_return.state, 'confirm')
        self.assertEqual(return_picking.return_order_pick_id, sale_return)
        self.assertTrue(return_picking.return_order_picking)
        self.assertIn('Damaged in transit', str(return_picking.note))

        # Test compute delivery picking count
        sale_return._compute_delivery_picking_count()
        self.assertEqual(sale_return.delivery_count, len(out_picking))
        self.assertEqual(sale_return.picking_count, 1)

        # Test action_view_picking
        action_pick = sale_return.action_view_picking()
        self.assertTrue(action_pick)
        self.assertEqual(action_pick.get('res_id'), return_picking.id)

        # Test action_view_delivery
        action_del = sale_return.action_view_delivery()
        self.assertTrue(action_del)

        # Test cancel
        sale_return.return_cancel()
        self.assertEqual(sale_return.state, 'cancel')
        self.assertEqual(return_picking.state, 'cancel')

    def test_onchange_sale_order_and_product_id(self):
        """Test onchange methods on sale.return."""
        sale_return = self.env['sale.return'].new({
            'order_id': self.sale_order,
            'product_id': self.product,
            'source_pick_ids': self.sale_order.picking_ids,
        })
        res_order = sale_return._onchange_sale_order()
        self.assertEqual(sale_return.partner_id, self.sale_order.partner_id)
        self.assertIn('domain', res_order)

        # Onchange product id
        sale_return._onchange_product_id()
        expected_qty = sum(self.sale_order.picking_ids.mapped('move_ids').filtered(
            lambda m: m.product_id == self.product
        ).mapped('quantity'))
        self.assertEqual(sale_return.received_qty, expected_qty)

    def _new_return(self, **vals):
        return self.env['sale.return'].create(dict({
            'order_id': self.sale_order.id,
            'product_id': self.product.id,
            'partner_id': self.partner.id,
            'quantity': 1.0,
        }, **vals))

    def _new_picking(self, picking_type, **vals):
        return self.env['stock.picking'].create(dict({
            'picking_type_id': picking_type.id,
            'location_id': picking_type.default_location_src_id.id,
            'location_dest_id': picking_type.default_location_dest_id.id,
        }, **vals))

    def test_return_confirm_without_return_picking_type(self):
        """return_confirm returns False when no return operation type is set."""
        out_picking = self.sale_order.picking_ids
        out_picking.picking_type_id.return_picking_type_id = False
        sale_return = self._new_return()
        self.assertFalse(sale_return.return_confirm())
        self.assertEqual(sale_return.state, 'draft')

    def test_action_views_without_pickings(self):
        """The smart buttons open an empty list instead of crashing."""
        sale_return = self._new_return()
        action_pick = sale_return.action_view_picking()
        self.assertFalse(action_pick['res_id'])
        self.assertFalse(action_pick['context']['default_picking_type_id'])
        action_del = sale_return.action_view_delivery()
        self.assertFalse(action_del['res_id'])

    def test_action_views_multiple_pickings(self):
        """With several pickings the actions filter by domain."""
        sale_return = self._new_return()
        in_type = self.warehouse.in_type_id
        out_type = self.warehouse.out_type_id
        returns = self._new_picking(in_type, return_order_pick_id=sale_return.id,
                                    return_order_picking=True) \
            | self._new_picking(in_type, return_order_pick_id=sale_return.id,
                                return_order_picking=True)
        deliveries = self._new_picking(out_type, return_order_id=sale_return.id) \
            | self._new_picking(out_type, return_order_id=sale_return.id)

        action_pick = sale_return.action_view_picking()
        self.assertEqual(action_pick['domain'], [('id', 'in', returns.ids)])
        self.assertEqual(action_pick['context']['default_picking_type_id'], in_type.id)

        action_del = sale_return.action_view_delivery()
        self.assertEqual(action_del['domain'], [('id', 'in', deliveries.ids)])
        self.assertEqual(action_del['context']['default_picking_type_id'], out_type.id)

    def test_compute_counts_without_pickings(self):
        """Counts fall back to a search when the one2many fields are empty."""
        sale_return = self._new_return()
        sale_return._compute_delivery_picking_count()
        self.assertEqual(sale_return.delivery_count, 0)
        self.assertEqual(sale_return.picking_count, 0)

    def test_onchange_sale_order_without_delivery(self):
        """Without deliveries the product domain comes from the order lines."""
        quotation = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id})],
        })
        sale_return = self.env['sale.return'].new({'order_id': quotation})
        res = sale_return._onchange_sale_order()
        self.assertEqual(res['domain']['product_id'], [('id', 'in', [self.product.id])])
        self.assertEqual(sale_return.partner_id, self.partner)
