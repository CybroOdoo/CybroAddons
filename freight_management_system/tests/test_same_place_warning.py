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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSamePlaceWarning(TransactionCase):
    """A leg, or the cargo, that starts and ends in the same place is warned about, never refused."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.customer = Partner.create({'name': 'Exporter', 'is_company': True})
        cls.factory = Partner.create({'name': 'Factory', 'city': 'Springfield'})
        cls.annex = Partner.create({'name': 'Factory Annex', 'city': ' springfield '})
        cls.port = Partner.create({'name': 'Port', 'city': 'Portville'})
        cls.depot = Partner.create({'name': 'Depot', 'city': 'Shelbyville'})
        cls.product = cls.env['product.product'].create({
            'name': 'Crates', 'type': 'consu', 'is_storable': False, 'weight': 10, 'volume': 1,
            'categ_id': cls.env.ref('freight_management_system.product_category_cargo_general').id})

    def _shipment(self, pickup, delivery, mode='intermodal'):
        Picking = self.env['stock.picking']
        return Picking.browse(Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': pickup.id, 'delivery_id': delivery.id, 'mode': mode,
            'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': self.product.id, 'qty': 1, 'weight': 10, 'volume': 1}]}))

    # ------------------------------------------------------------------
    # the cargo
    # ------------------------------------------------------------------
    def test_cargo_with_different_ends_has_no_warning(self):
        self.assertFalse(self._shipment(self.factory, self.depot).freight_same_place_warning)

    def test_cargo_with_the_very_same_partner_is_still_refused(self):
        """The existing rule is kept: one partner cannot be both pickup and delivery."""
        with self.assertRaises(ValidationError):
            self._shipment(self.factory, self.factory)

    def test_cargo_in_the_same_town_ignores_case_and_spacing(self):
        shipment = self._shipment(self.factory, self.annex)
        self.assertIn("Springfield", shipment.freight_same_place_warning)

    def test_cargo_warning_never_blocks_and_reaches_the_console(self):
        shipment = self._shipment(self.factory, self.annex, mode='ftl')
        data = self.env['stock.picking'].freight_console_read(shipment.id)
        self.assertEqual(data['same_place_warning'], shipment.freight_same_place_warning)
        self.assertTrue(shipment.exists())
        shipment.partner_id = self.depot
        self.assertFalse(shipment.freight_same_place_warning, "the warning follows the addresses")

    # ------------------------------------------------------------------
    # legs
    # ------------------------------------------------------------------
    def _leg(self, shipment, **vals):
        return self.env['freight.leg'].create(dict(vals, picking_id=shipment.id, mode='ftl'))

    def test_leg_with_different_ends_has_no_warning(self):
        shipment = self._shipment(self.factory, self.depot)
        self.assertFalse(self._leg(shipment, dest_id=self.port.id).same_place_warning)

    def test_leg_starting_and_ending_at_the_same_partner(self):
        shipment = self._shipment(self.factory, self.depot)
        leg = self._leg(shipment, origin_id=self.port.id, dest_id=self.port.id)
        self.assertIn("Leg 1", leg.same_place_warning)
        self.assertIn("Portville", leg.same_place_warning)

    def test_leg_places_that_read_alike(self):
        shipment = self._shipment(self.factory, self.depot)
        leg = self._leg(shipment, origin_place='Port  Said', dest_place=' port said')
        self.assertTrue(leg.same_place_warning)
        leg.dest_place = 'Alexandria'
        self.assertFalse(leg.same_place_warning, "the warning goes once the places differ")

    def test_leg_chained_from_the_previous_destination(self):
        shipment = self._shipment(self.factory, self.depot)
        first = self._leg(shipment, dest_id=self.port.id)
        second = self._leg(shipment, dest_id=self.port.id)
        self.assertEqual(second.origin_id, self.port, "a leg starts where the previous one ended")
        self.assertFalse(first.same_place_warning)
        self.assertTrue(second.same_place_warning)

    def test_leg_warning_never_blocks_and_reaches_the_console(self):
        shipment = self._shipment(self.factory, self.depot)
        leg = self._leg(shipment, origin_place='Rotterdam', dest_place='rotterdam')
        self.assertTrue(leg.exists())
        legs = self.env['stock.picking'].freight_console_read(shipment.id)['legs']
        self.assertEqual(legs[0]['same_place_warning'], leg.same_place_warning)
