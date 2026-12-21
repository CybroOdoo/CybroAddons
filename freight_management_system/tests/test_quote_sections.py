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
import importlib.util
import pathlib
import importlib.util
import pathlib

from odoo.tests import TransactionCase, tagged

from .common import book_quote


@tagged('post_install', '-at_install')
class TestQuoteSections(TransactionCase):
    """A carrier quote groups its lines under section headers: what it covers, and the transport mode."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        cls.carrier = Partner.create({'name': 'Sectioned Lines', 'is_freight_carrier': True, 'is_company': True})
        cls.customer = Partner.create({'name': 'Exporter', 'is_company': True})
        cls.factory = Partner.create({'name': 'Factory', 'city': 'Springfield'})
        cls.port = Partner.create({'name': 'Port', 'city': 'Portville'})
        cls.depot = Partner.create({'name': 'Depot', 'city': 'Shelbyville'})
        cls.product = cls.env['product.product'].create({
            'name': 'Crates', 'type': 'consu', 'is_storable': False, 'weight': 10, 'volume': 1,
            'categ_id': cls.env.ref('freight_management_system.product_category_cargo_general').id})

    def _shipment(self, mode):
        Picking = self.env['stock.picking']
        return Picking.browse(Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.factory.id, 'delivery_id': self.depot.id,
            'mode': mode, 'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': self.product.id, 'qty': 1, 'weight': 10, 'volume': 1}]}))

    def _sections(self, order):
        return order.order_line.filtered(lambda line: line.display_type == 'line_section').sorted('sequence').mapped('name')

    def test_plain_shipment_quote_has_scope_and_mode_sections(self):
        shipment = self._shipment('ocean')
        order = shipment._freight_request_quotes(carriers=self.carrier)
        self.assertEqual(self._sections(order), ["Whole shipment · Springfield → Shelbyville",
                                                 "Transport mode: Ocean"])
        lines = order.order_line.sorted('sequence')
        self.assertEqual([bool(line.display_type) for line in lines], [True, True, False],
                         "the headers come first, then the line haul")

    def test_leg_quote_names_the_leg_and_its_mode(self):
        shipment = self._shipment('intermodal')
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id}])
        order = shipment._freight_request_quotes(legs[1], self.carrier)
        self.assertEqual(self._sections(order), ["Leg 2 · Portville → Shelbyville", "Transport mode: Ocean"])

    def test_through_quote_lists_the_modes_of_every_leg(self):
        shipment = self._shipment('intermodal')
        self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id}])
        order = shipment._freight_request_quotes(carriers=self.carrier)
        self.assertEqual(self._sections(order), ["Whole shipment · Springfield → Shelbyville",
                                                 "Transport mode: Intermodal (Truck FTL → Ocean)"])

    def test_sections_do_not_disturb_the_price_or_booking(self):
        shipment = self._shipment('ftl')
        order = shipment._freight_request_quotes(carriers=self.carrier)
        self.assertEqual(order.amount_untaxed, 0.0)
        order.freight_quote_amount = 850.0
        self.assertEqual(order.amount_untaxed, 850.0, "the price goes on the line haul, not on a header")
        self.assertEqual(len(order.order_line), 3)
        book_quote(order)
        self.assertEqual(order.state, 'purchase')
        self.assertEqual(shipment.freight_cost, 850.0)

    # ------------------------------------------------------------------
    # quotes made before the headers existed
    # ------------------------------------------------------------------
    def _legacy(self, order):
        """Make the quote look like one from before the headers existed."""
        order.order_line.filtered(lambda line: line.display_type).unlink()
        self.assertFalse(self._sections(order))
        return order

    def test_old_quotes_get_the_headers_above_their_lines(self):
        shipment = self._shipment('ocean')
        order = self._legacy(shipment._freight_request_quotes(carriers=self.carrier))
        order.freight_quote_amount = 640.0
        self.assertEqual(order._freight_add_quote_sections(), order)
        self.assertEqual(self._sections(order), ["Whole shipment · Springfield → Shelbyville",
                                                 "Transport mode: Ocean"])
        lines = order.order_line.sorted(lambda line: (line.sequence, line.id))
        self.assertEqual([bool(rec.display_type) for rec in lines], [True, True, False], "headers above the line haul")
        self.assertEqual(order.amount_untaxed, 640.0, "the price is untouched")

    def test_old_leg_quote_gets_its_leg_and_mode(self):
        shipment = self._shipment('intermodal')
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id}])
        order = self._legacy(shipment._freight_request_quotes(legs[0], self.carrier))
        order._freight_add_quote_sections()
        self.assertEqual(self._sections(order), ["Leg 1 · Springfield → Portville", "Transport mode: Truck FTL"])

    def test_booked_old_quote_keeps_its_state_and_cost(self):
        shipment = self._shipment('ftl')
        order = shipment._freight_request_quotes(carriers=self.carrier)
        order.freight_quote_amount = 900.0
        book_quote(order)
        self._legacy(order)
        order._freight_add_quote_sections()
        self.assertEqual(order.state, 'purchase')
        self.assertEqual(len(self._sections(order)), 2)
        self.assertEqual(shipment.freight_cost, 900.0)

    def test_adding_the_headers_twice_changes_nothing(self):
        order = self._legacy(self._shipment('ftl')._freight_request_quotes(carriers=self.carrier))
        order._freight_add_quote_sections()
        self.assertFalse(order._freight_add_quote_sections(), "already has its headers")
        self.assertEqual(len(self._sections(order)), 2)

    def test_quotes_without_a_shipment_are_skipped(self):
        other = self.env['purchase.order'].create({'partner_id': self.carrier.id})
        self.assertFalse(other._freight_add_quote_sections())
        self.assertFalse(other.order_line)

    def test_migration_covers_every_old_quote(self):
        shipment = self._shipment('ocean')
        order = self._legacy(shipment._freight_request_quotes(carriers=self.carrier))
        path = pathlib.Path(__file__).parent.parent / 'migrations' / '20.0.1.0.3' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('freight_post_migrate_1_0_3', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, '20.0.1.0.2')
        order.invalidate_recordset()
        self.assertEqual(len(self._sections(order)), 2)

    # ------------------------------------------------------------------
    # the sections of the quotes list on the shipment
    # ------------------------------------------------------------------
    def test_list_section_of_a_plain_quote(self):
        order = self._shipment('ocean')._freight_request_quotes(carriers=self.carrier)
        self.assertEqual(order.freight_section, "Whole shipment · Springfield → Shelbyville")
        self.assertEqual(order.freight_section_mode, "Ocean")
        self.assertEqual(order.freight_section_order, 0)

    def test_list_sections_of_leg_and_through_quotes(self):
        shipment = self._shipment('intermodal')
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id}])
        leg1 = shipment._freight_request_quotes(legs[0], self.carrier)
        leg2 = shipment._freight_request_quotes(legs[1], self.carrier)
        through = shipment._freight_request_quotes(carriers=self.carrier)
        self.assertEqual(leg1.freight_section, "Leg 1 · Springfield → Portville")
        self.assertEqual(leg1.freight_section_mode, "Truck FTL")
        self.assertEqual(leg2.freight_section_mode, "Ocean")
        self.assertEqual(through.freight_section_mode, "Intermodal (Truck FTL → Ocean)")
        ordered = (leg2 | through | leg1).sorted('freight_section_order')
        self.assertEqual(ordered, through | leg1 | leg2, "the whole shipment first, then the legs in order")
        self.assertEqual(sorted({leg1.freight_section_order, leg2.freight_section_order}),
                         [legs[0].sequence, legs[1].sequence])

    def test_list_section_follows_a_change_of_leg(self):
        shipment = self._shipment('intermodal')
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id}])
        order = shipment._freight_request_quotes(legs[0], self.carrier)
        order.freight_leg_id = legs[1]
        self.assertEqual(order.freight_section_mode, "Ocean")
        legs[1].mode = 'rail'
        self.assertEqual(order.freight_section_mode, "Rail")

    def test_list_section_is_empty_without_a_shipment(self):
        other = self.env['purchase.order'].create({'partner_id': self.carrier.id})
        self.assertFalse(other.freight_section)
        self.assertEqual(other.freight_section_order, 0)
