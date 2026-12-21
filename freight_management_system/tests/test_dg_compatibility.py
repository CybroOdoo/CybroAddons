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
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgCompatibility(FreightDgCase):
    """Dangerous lines in one shipment are checked against the configured segregation rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rule = cls.env['freight.dg.segregation.rule']
        cls.Rule.search([]).unlink()

    def _rule(self, result, mode=None, class_a='3', class_b='5.1', **vals):
        return self.Rule.create({'name': 'Test rule', 'result': result, 'class_a': class_a, 'class_b': class_b,
                                 'transport_mode_id': self.mode[mode].id if mode else False, **vals})

    def _mixed_dg(self, mode='ocean'):
        return self._shipment([(self.paint, 300), (self.oxidizer, 100)], mode=mode)

    def test_no_rule_assumes_nothing(self):
        compat = self._mixed_dg()._freight_dg_compat()
        self.assertEqual(compat['status'], 'review', "different classes with no rule need a manual review")
        self.assertFalse(any(i['blocks'] for i in compat['issues']))

    def test_the_same_substance_is_compatible(self):
        shipment = self._shipment([(self.paint, 300), (self.paint, 100)])
        self.assertEqual(shipment._freight_dg_compat()['status'], 'compatible')

    def test_a_single_dangerous_line_is_not_checked(self):
        shipment = self._shipment([(self.paint, 300), (self.furniture, 100)])
        self.assertEqual(shipment._freight_dg_compat()['status'], 'na')
        self.assertEqual(shipment.freight_dg_compat_status, 'na')

    def test_a_rule_can_make_a_pair_compatible(self):
        self._rule('compatible')
        self.assertEqual(self._mixed_dg()._freight_dg_compat()['status'], 'compatible')

    def test_segregation_required_warns_without_blocking(self):
        self._rule('segregation', note="Keep apart by one container.")
        shipment = self._mixed_dg()
        compat = shipment._freight_dg_compat()
        self.assertEqual(compat['status'], 'segregation')
        self.assertFalse(any(i['blocks'] for i in compat['issues']))
        self.assertIn("Keep apart by one container.", shipment.freight_dg_compat_text)

    def test_an_incompatible_pair_blocks_loading_together(self):
        self._rule('incompatible')
        compat = self._mixed_dg()._freight_dg_compat()
        self.assertEqual(compat['status'], 'incompatible')
        self.assertTrue(compat['issues'][0]['blocks'])
        self.assertIn("cannot be loaded together", compat['issues'][0]['text'])

    def test_separate_transport_units_meet_the_rule(self):
        self._rule('incompatible')
        shipment = self._mixed_dg()
        self._dg(shipment, self.paint).freight_transport_unit = 'CONT-1'
        self.assertEqual(shipment._freight_dg_compat()['status'], 'incompatible', "one unit named is not enough")
        self._dg(shipment, self.oxidizer).freight_transport_unit = 'CONT-2'
        compat = shipment._freight_dg_compat()
        self.assertEqual(compat['status'], 'compatible', "the customer's shipment is not blocked: two units")
        self._dg(shipment, self.oxidizer).freight_transport_unit = 'CONT-1'
        self.assertEqual(shipment._freight_dg_compat()['status'], 'incompatible', "the same unit again")

    def test_rules_follow_the_transport_mode(self):
        self._rule('incompatible', mode='ocean')
        self.assertEqual(self._mixed_dg('ocean')._freight_dg_compat()['status'], 'incompatible')
        self.assertEqual(self._mixed_dg('ftl')._freight_dg_compat()['status'], 'review', "no road rule configured")

    def test_the_most_specific_rule_wins(self):
        self._rule('incompatible')
        self._rule('segregation', mode='ocean')
        self.assertEqual(self._mixed_dg('ocean')._freight_dg_compat()['status'], 'segregation')
        self.assertEqual(self._mixed_dg('ftl')._freight_dg_compat()['status'], 'incompatible')

    def test_a_rule_works_in_both_directions_and_on_the_main_class(self):
        self._rule('incompatible', class_a='5', class_b='3')
        self.assertEqual(self._mixed_dg()._freight_dg_compat()['status'], 'incompatible', "5 covers 5.1; A and B swap")

    def test_rules_can_look_at_packing_group_and_subsidiary_risk(self):
        self._rule('incompatible', packing_group_a='I')
        self.assertEqual(self._mixed_dg()._freight_dg_compat()['status'], 'review', "paint is group II")
        self.paint.packing_group = 'I'
        self._dg(self._mixed_dg(), self.paint)
        shipment = self._mixed_dg()
        self.assertEqual(shipment._freight_dg_compat()['status'], 'incompatible')
        self.Rule.search([]).unlink()
        self._rule('segregation', class_a='', class_b='', subsidiary_class='8')
        self._dg(shipment, self.oxidizer).freight_subsidiary_risk_class = '8'
        self.assertEqual(shipment._freight_dg_compat()['status'], 'segregation')

    def test_intermodal_checks_every_mode_of_the_journey(self):
        self._rule('incompatible', mode='ocean')
        shipment = self._shipment([(self.paint, 300), (self.oxidizer, 100)], mode='intermodal')
        self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.hub.id},
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.depot.id}])
        compat = shipment._freight_dg_compat()
        self.assertEqual(compat['status'], 'incompatible')
        self.assertEqual({i['mode'].code for i in compat['issues'] if i['blocks']}, {'ocean'})
        self.assertEqual({i['mode'].code for i in compat['issues'] if not i['blocks']}, {'ftl'}, "road: no rule, review")

    def test_a_rule_needs_a_real_hazard_class(self):
        with self.assertRaises(ValidationError):
            self._rule('incompatible', class_a='flammable')
