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
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgCargoLines(FreightDgCase):
    """Commodity classification and the dangerous goods details of cargo lines."""

    # ------------------------------------------------------------------
    # commodity
    # ------------------------------------------------------------------
    def test_commodity_follows_its_class(self):
        self.assertFalse(self.furniture.is_hazardous)
        self.assertTrue(self.paint.is_hazardous)
        self.assertFalse(self.paint.dg_generic, "a commodity with its details is not a catch-all")

    def test_dangerous_commodity_without_details_is_a_catch_all(self):
        self.assertTrue(self.generic.is_hazardous)
        self.assertTrue(self.generic.dg_generic)

    def test_un_number_is_normalised_and_validated(self):
        self.paint.un_number = 'un 1263'
        self.assertEqual(self.paint.un_number, 'UN1263')
        self.paint.un_number = '1993'
        self.assertEqual(self.paint.un_number, 'UN1993')
        with self.assertRaises(ValidationError):
            self.paint.un_number = 'UN12'

    def test_dangerous_commodity_needs_its_details_unless_per_shipment(self):
        with self.assertRaises(ValidationError):
            self.env['freight.commodity'].create({
                'name': 'Missing DG Fields', 'category_id': self.dg_class.id,
            })
        with self.assertRaises(ValidationError):
            self.paint.write({'proper_shipping_name': False})
        self.paint.write({'dg_generic': True, 'proper_shipping_name': False})
        self.assertTrue(self.paint.dg_generic)

    def test_only_a_dg_manager_changes_the_classification(self):
        user = new_test_user(self.env, 'dg_plain', groups='stock.group_stock_manager')
        with self.assertRaises(AccessError):
            self.paint.with_user(user).write({'un_number': 'UN1993'})
        manager = new_test_user(self.env, 'dg_boss', groups='stock.group_stock_user,freight_management_system.group_freight_dg_manager')
        self.paint.with_user(manager).write({'flash_point': 15.0})
        self.assertEqual(self.paint.flash_point, 15.0)
        with self.assertRaises(AccessError):  # HS codes belong to the customs verifiers
            self.furniture.with_user(user).write({'hs_code': '9403'})

    # ------------------------------------------------------------------
    # cargo lines
    # ------------------------------------------------------------------
    def test_normal_line_has_no_dg_details(self):
        shipment = self._shipment([(self.furniture, 500)])
        line = shipment.move_ids
        self.assertEqual(line.freight_cargo_type, 'normal')
        self.assertFalse(line.freight_un_number or line.freight_hazard_class)

    def test_dangerous_line_starts_from_the_commodity(self):
        line = self._shipment([(self.paint, 500)]).move_ids
        self.assertEqual(line.freight_cargo_type, 'dangerous')
        self.assertEqual(line.freight_un_number, 'UN1263')
        self.assertEqual(line.freight_proper_shipping_name, 'Paint')
        self.assertEqual(line.freight_hazard_class, '3')
        self.assertEqual(line.freight_packing_group, 'II')
        self.assertEqual(line.freight_flash_point, 12.0)

    def test_line_keeps_its_weight_volume_and_commodity(self):
        line = self._shipment([(self.paint, 500)]).move_ids
        self.assertEqual(line.freight_weight, 500)
        self.assertEqual(line.freight_volume, 1)
        self.assertEqual(line.freight_commodity_id, self.paint)

    def test_line_details_can_be_corrected_per_shipment(self):
        line = self._shipment([(self.paint, 500)]).move_ids
        line.write({'freight_un_number': '1950', 'freight_is_limited_quantity': True})
        self.assertEqual(line.freight_un_number, 'UN1950')
        self.assertTrue(line.freight_is_limited_quantity)
        self.paint.flash_point = 30.0
        self.assertEqual(line.freight_flash_point, 12.0, "a change on the commodity does not rewrite shipped lines")

    def test_changing_the_commodity_starts_the_line_again(self):
        line = self._shipment([(self.paint, 500)]).move_ids
        line.freight_commodity_id = self.furniture
        self.assertEqual(line.freight_cargo_type, 'normal')
        self.assertFalse(line.freight_un_number)

    def test_dangerous_line_without_a_un_number_is_refused(self):
        with self.assertRaisesRegex(ValidationError, "UN number"):
            self._shipment([(self.generic, 100)])

    def test_dangerous_line_with_a_un_number_is_accepted_from_a_catch_all(self):
        shipment = self._shipment([(self.furniture, 50)])
        move = shipment.move_ids.copy({'product_id': self.generic.product_id.id, 'picking_id': shipment.id,
                                       'freight_commodity_id': self.generic.id, 'freight_cargo_type': 'dangerous',
                                       'freight_un_number': 'UN1266', 'freight_proper_shipping_name': 'Perfumery',
                                       'freight_hazard_class': '3'})
        self.assertEqual(move.freight_un_number, 'UN1266')
        self.assertEqual(move.freight_cargo_type, 'dangerous')

    def test_a_line_can_be_dangerous_even_if_its_commodity_is_not(self):
        line = self._shipment([(self.furniture, 50)]).move_ids
        line.write({'freight_cargo_type': 'dangerous', 'freight_un_number': 'UN1263',
                    'freight_proper_shipping_name': 'Paint', 'freight_hazard_class': '3'})
        self.assertEqual(line.freight_cargo_type, 'dangerous', "the shipment's classification is not the commodity's")

    def test_only_a_dg_manager_marks_dangerous_cargo_as_normal(self):
        line = self._shipment([(self.paint, 500)]).move_ids
        user = new_test_user(self.env, 'dg_loader', groups='stock.group_stock_manager')
        with self.assertRaises(AccessError):
            line.with_user(user).write({'freight_cargo_type': 'normal'})
        manager = new_test_user(self.env, 'dg_chief', groups='stock.group_stock_user,freight_management_system.group_freight_dg_manager')
        line.with_user(manager).write({'freight_cargo_type': 'normal'})
        self.assertEqual(line.freight_cargo_type, 'normal')
