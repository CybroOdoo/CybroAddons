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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTextileSale(TransactionCase):
    """Test textile sales order validations and delivery propagation."""

    @classmethod
    def setUpClass(cls):
        """Prepare buyer, transporter, and finished fabric product."""
        super().setUpClass()
        cls.buyer = cls.env['res.partner'].create({'name': 'Urban Garments', 'is_customer': True})
        cls.transporter = cls.env['res.partner'].create({'name': 'Blue Star', 'is_transporter': True})
        cls.fabric = cls.env['product.product'].create({
            'name': 'Navy Poplin',
            'type': 'consu',
            'is_material': True,
            'material_type': 'finished_fabric',
        })

    def _make_order(self, partner=None, **line_vals):
        """Create a textile sale order with default fabric attributes."""
        line = {
            'product_id': self.fabric.id,
            'product_uom_qty': 10.0,
            'textile_shade': 'Navy',
            'textile_gsm': 120.0,
            'textile_width': 58.0,
        }
        line.update(line_vals)
        return self.env['sale.order'].create({
            'partner_id': (partner or self.buyer).id,
            'is_textile_order': True,
            'transporter_id': self.transporter.id,
            'order_line': [Command.create(line)],
        })

    def test_01_any_customer_can_confirm(self):
        """Any customer can confirm a valid textile sales order."""
        partner = self.env['res.partner'].create({'name': 'Regular Customer'})
        order = self._make_order(partner=partner)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_02_fabric_details_required(self):
        """Textile orders reject confirmation when shade is missing."""
        with self.assertRaises(UserError):
            self._make_order(textile_shade=False).action_confirm()

    def test_03_ordinary_order_is_not_checked(self):
        """Non-textile sales orders bypass fabric specification checks."""
        partner = self.env['res.partner'].create({'name': 'Walk In'})
        order = self._make_order(partner=partner, textile_shade=False)
        order.is_textile_order = False
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_04_delivery_gets_transporter_and_shade(self):
        """Outgoing deliveries receive transporter and line fabric shade."""
        order = self._make_order()
        order.action_confirm()
        self.assertEqual(order.picking_ids.transporter_id, self.transporter)
        self.assertEqual(order.picking_ids.move_ids.textile_shade, 'Navy')

    def test_05_failed_check_blocks_delivery(self):
        """Failed quality checks block outgoing sales delivery validation."""
        if 'textile.quality.check' not in self.env:
            self.skipTest('Textile Quality is not installed.')
        order = self._make_order()
        order.action_confirm()
        picking = order.picking_ids
        self.env['textile.quality.check'].create({
            'picking_id': picking.id,
            'product_id': self.fabric.id,
            'company_id': picking.company_id.id,
        }).do_fail()
        with self.assertRaisesRegex(UserError, 'Failed quality checks'):
            picking.button_validate()
        self.assertNotEqual(picking.state, 'done')
