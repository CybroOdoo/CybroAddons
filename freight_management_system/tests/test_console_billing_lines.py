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
from odoo import Command
from odoo.tests import tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestConsoleBillingLines(FreightDgCase):
    """The Billing step lists the customer's charges: never a section, a note or a row called "false"."""

    def test_sections_notes_and_empty_lines_make_no_row(self):
        shipment = self._shipment([(self.furniture, 5)])
        product = self.furniture.product_id
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [
                Command.create({'display_type': 'line_section', 'name': "Freight"}),
                Command.create({'product_id': product.id, 'name': "Haulage to Berlin", 'product_uom_qty': 1,
                                'price_unit': 120.0}),
                Command.create({'display_type': 'line_note', 'name': "Documents required"}),
                Command.create({'product_id': product.id, 'name': False, 'product_uom_qty': 1, 'price_unit': 30.0}),
                Command.create({'name': False, 'product_uom_qty': 0, 'price_unit': 0.0}),  # empty: no product, no name
            ]})
        shipment.freight_sale_id = order
        lines = self.env['stock.picking'].freight_console_read(shipment.id)['billing']['order']['lines']
        self.assertEqual(len(lines), 2, "the section, the note and the empty line are left out")
        for line in lines:
            self.assertIsInstance(line['product'], str)
            self.assertIsInstance(line['name'], str)
            self.assertTrue(line['product'], "a row always has a label")
            self.assertNotEqual(str(line['product']).lower(), 'false')
        self.assertEqual(sum(line['subtotal'] for line in lines), 150.0)

    def test_a_line_without_a_name_is_labelled_by_its_product(self):
        shipment = self._shipment([(self.furniture, 5)])
        product = self.furniture.product_id
        shipment.freight_sale_id = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': product.id, 'product_uom_qty': 1, 'price_unit': 10.0})]})
        shipment.freight_sale_id.order_line.name = False
        (line,) = self.env['stock.picking'].freight_console_read(shipment.id)['billing']['order']['lines']
        self.assertEqual(line['product'], product.display_name)
        self.assertEqual(line['name'], product.display_name)
