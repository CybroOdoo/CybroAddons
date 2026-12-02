# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPurchaseOrderLine(TransactionCase):
    """Catch weight behaviour of purchase order lines."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_unit = cls.env.ref('uom.product_uom_unit')
        cls.uom_kg = cls.env.ref('uom.product_uom_kgm')
        cls.vendor = cls.env['res.partner'].create({'name': 'CW Vendor'})
        cls.cw_product = cls.env['product.product'].create({
            'name': 'CW Fish',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.uom_unit.id,
            'list_price': 12.5,
            'purchase_method': 'receive',
            'catch_weight_ok': True,
            'cw_uom_id': cls.uom_kg.id,
            'average_cw_qty': 2.5,
        })
        cls.plain_product = cls.env['product.product'].create({
            'name': 'Plain Box',
            'type': 'consu',
            'uom_id': cls.uom_unit.id,
            'list_price': 7.0,
        })

    def _new_order_form(self):
        order_form = Form(self.env['purchase.order'])
        order_form.partner_id = self.vendor
        return order_form

    def test_onchange_product_fills_cw_values(self):
        """A catch weight product sets the CW UoM, CW quantity and price."""
        order_form = self._new_order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.cw_product
            line.product_qty = 4
            self.assertEqual(line.cw_uom_id, self.uom_kg)
            self.assertAlmostEqual(line.cw_qty, 10.0)
            self.assertAlmostEqual(line.price_unit, 12.5)

    def test_onchange_cw_qty_updates_product_qty(self):
        """Editing the CW quantity recomputes the ordered quantity."""
        order_form = self._new_order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.cw_product
            line.cw_qty = 15
            self.assertAlmostEqual(line.product_qty, 6.0)

    def test_same_uom_keeps_quantities_aligned(self):
        """When the CW UoM equals the line UoM both quantities match."""
        self.cw_product.cw_uom_id = self.uom_unit
        line = self.env['purchase.order.line'].new({
            'product_id': self.cw_product.id,
            'uom_id': self.uom_unit.id,
            'cw_uom_id': self.uom_unit.id,
            'product_qty': 1,
            'cw_qty': 8,
        })
        line._onchange_cw_qty()
        self.assertAlmostEqual(line.product_qty, 8.0)
        line.cw_qty = 3
        line._onchange_product_id_product_qty()
        self.assertAlmostEqual(line.product_qty, 3.0)

    def test_non_cw_product_is_untouched(self):
        """Products without catch weight keep their standard values."""
        order_form = self._new_order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.plain_product
            line.product_qty = 5
            self.assertFalse(line.cw_uom_id)
            self.assertEqual(line.cw_qty, 0.0)
            line.cw_qty = 9
            self.assertAlmostEqual(line.product_qty, 5.0)

    def test_cw_received_and_invoiced(self):
        """Received and billed quantities are converted to catch weight."""
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [(0, 0, {
                'product_id': self.cw_product.id,
                'product_qty': 4,
                'price_unit': 12.5,
            })],
        })
        line = order.order_line
        self.assertEqual(line.cw_received, 0.0)
        self.assertEqual(line.cw_invoiced, 0.0)

        order.button_confirm()
        picking = order.picking_ids
        picking.move_ids.quantity = 4
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        line.invalidate_recordset()
        self.assertAlmostEqual(line.cw_received, 10.0)
        self.assertEqual(line.cw_uom_id, self.uom_kg)

        order.action_create_invoice()
        line.invalidate_recordset()
        self.assertAlmostEqual(line.cw_invoiced, 10.0)
