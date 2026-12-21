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
from odoo.tests import tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgClassification(FreightDgCase):
    """The shipment is Normal, Dangerous or Mixed, from its cargo lines."""

    def test_normal_cargo(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200)])
        self.assertEqual(shipment.freight_cargo_type, 'normal')
        self.assertFalse(shipment.freight_is_hazardous)
        self.assertEqual(shipment.freight_dg_line_count, 0)
        self.assertFalse(shipment.freight_dg_summary)

    def test_dangerous_goods_only(self):
        shipment = self._shipment([(self.paint, 500), (self.solvent, 300)])
        self.assertEqual(shipment.freight_cargo_type, 'dangerous')
        self.assertTrue(shipment.freight_is_hazardous, "the existing flag still works")
        self.assertEqual(shipment.freight_dg_line_count, 2)
        self.assertEqual(shipment.freight_dg_summary, "2 dangerous line(s): UN1263, UN1993 · 800 kg")

    def test_mixed_cargo(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200), (self.paint, 300)])
        self.assertEqual(shipment.freight_cargo_type, 'mixed')
        self.assertTrue(shipment.freight_is_hazardous)
        self.assertEqual(shipment.freight_dg_line_count, 1)
        self.assertEqual(shipment.move_ids.filtered(lambda m: m.freight_cargo_type == 'normal').mapped('freight_weight'),
                         [500, 200])

    def test_the_example_with_four_lines(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200), (self.paint, 300),
                                   (self.solvent, 100)])
        self.assertEqual(shipment.freight_cargo_type, 'mixed')
        self.assertEqual(shipment.freight_dg_line_count, 2)

    def test_a_shipment_without_cargo_has_no_classification(self):
        Picking = self.env['stock.picking']
        shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.factory.id, 'delivery_id': self.depot.id,
            'mode': 'ftl'}))
        self.assertFalse(shipment.freight_cargo_type)
        self.assertFalse(shipment.freight_is_hazardous)
        self.assertEqual(shipment.freight_dg_line_count, 0)

    def test_classification_follows_the_lines(self):
        shipment = self._shipment([(self.furniture, 500)])
        self.assertEqual(shipment.freight_cargo_type, 'normal')
        # a dangerous line is added: normal becomes mixed
        paint = shipment.move_ids.copy({
            'picking_id': shipment.id, 'product_id': self.paint.product_id.id,
            'freight_commodity_id': self.paint.id, 'freight_cargo_type': 'dangerous',
            'freight_un_number': 'UN1263', 'freight_proper_shipping_name': 'Paint', 'freight_hazard_class': '3'})
        self.assertEqual(shipment.freight_cargo_type, 'mixed')
        # the normal line goes: only dangerous goods are left
        shipment.move_ids.filtered(lambda m: m.freight_cargo_type == 'normal').unlink()
        self.assertEqual(shipment.freight_cargo_type, 'dangerous')
        # the dangerous line is corrected to normal: all normal
        paint.write({'freight_cargo_type': 'normal'})
        self.assertEqual(shipment.freight_cargo_type, 'normal')

    def test_a_cancelled_line_does_not_count(self):
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300)])
        self.assertEqual(shipment.freight_cargo_type, 'mixed')
        self._dg(shipment, self.paint)._action_cancel()
        self.assertEqual(shipment.freight_cargo_type, 'normal')

    def test_changing_the_commodity_of_a_line_reclassifies_the_shipment(self):
        shipment = self._shipment([(self.furniture, 500)])
        shipment.move_ids.freight_commodity_id = self.paint
        self.assertEqual(shipment.freight_cargo_type, 'dangerous')

    def test_the_console_saves_and_reads_the_classification(self):
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300)])
        data = self.env['stock.picking'].freight_console_read(shipment.id)
        self.assertEqual(data['cargo_type'], 'mixed')
        self.assertEqual(data['cargo_type_label'], "Mixed cargo")
        self.assertEqual(data['dg_summary'], shipment.freight_dg_summary)
        lines = {line['product']: line for line in data['cargo']}
        self.assertEqual(lines[self.paint.product_id.display_name]['cargo_type'], 'dangerous')
        self.assertEqual(lines[self.furniture.product_id.display_name]['cargo_type'], 'normal')
