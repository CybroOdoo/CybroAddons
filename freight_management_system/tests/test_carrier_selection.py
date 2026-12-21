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

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCarrierSelection(TransactionCase):
    """Quote requests go to matching carriers only, chosen per shipment, leg or whole journey."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        Partner = env['res.partner']
        Mode = env['freight.transport.mode']
        cls.mode = {m.code: m for m in Mode.search([])}
        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        cls.india, cls.nl, cls.fr = (env.ref(f'base.{c}') for c in ('in', 'nl', 'fr'))

        def carrier(name, modes, **vals):
            return Partner.create({'name': name, 'is_freight_carrier': True, 'is_company': True,
                                   'freight_mode_ids': [Command.set([cls.mode[m].id for m in modes])],
                                   'freight_rating': 4.0,
                                   **vals})
        cls.trucker = carrier('Trucker', ['ftl', 'ltl'], freight_country_ids=[Command.set(cls.india.ids)])
        cls.liner = carrier('Liner', ['ocean'], freight_country_ids=[Command.set((cls.india | cls.nl).ids)])
        cls.flyer = carrier('Flyer', ['air'])
        cls.chain = carrier('Chain', ['intermodal'])

        cls.customer = Partner.create({'name': 'Exporter', 'is_company': True})
        cls.factory = Partner.create({'name': 'Factory', 'country_id': cls.india.id})
        cls.port = Partner.create({'name': 'Port', 'country_id': cls.india.id})
        cls.depot = Partner.create({'name': 'Depot', 'country_id': cls.nl.id})
        cls.product = env['product.product'].create({
            'name': 'Boxes', 'type': 'consu', 'is_storable': False, 'weight': 10, 'volume': 1,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id})

    @classmethod
    def _shipment(cls, mode, delivery=None):
        shipment_id = cls.env['stock.picking'].freight_console_save(False, {
            'customer_id': cls.customer.id, 'pickup_id': cls.factory.id,
            'delivery_id': (delivery or cls.depot).id, 'mode': mode, 'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': cls.product.id, 'qty': 1, 'weight': 10, 'volume': 1}]})
        return cls.env['stock.picking'].browse(shipment_id)

    def _by_carrier(self, shipment, leg=None):
        return {c['carrier'].name: c for c in shipment._freight_carrier_candidates(leg)}

    def _asked(self, shipment, leg=None):
        return shipment.freight_quote_ids.filtered(lambda q: q.freight_leg_id == (leg or q.freight_leg_id.browse())).partner_id

    # ------------------------------------------------------------------
    # mode and country
    # ------------------------------------------------------------------
    def test_mode_matching(self):
        shipment = self._shipment('ocean')
        got = self._by_carrier(shipment)
        self.assertTrue(got['Liner']['eligible'])
        self.assertFalse(got['Trucker']['eligible'])
        self.assertIn("Does not serve Ocean", got['Trucker']['reasons'][0])
        self.assertFalse(got['Flyer']['eligible'])

    def test_country_matching_needs_origin_and_destination(self):
        # the trucker only covers India: it cannot take an India -> Netherlands truck load
        shipment = self._shipment('ftl')
        got = self._by_carrier(shipment)
        self.assertFalse(got['Trucker']['eligible'])
        self.assertIn("destination", " ".join(got['Trucker']['reasons']))
        # but it can take a load that stays in India
        local = self._shipment('ftl', delivery=self.port)
        self.assertTrue(self._by_carrier(local)['Trucker']['eligible'])

    def test_empty_country_list_is_unrestricted(self):
        shipment = self._shipment('air')
        self.assertFalse(self.flyer.freight_country_ids)
        self.assertTrue(self._by_carrier(shipment)['Flyer']['eligible'])

    def test_unknown_country_never_excludes(self):
        self.depot.country_id = False
        shipment = self._shipment('ocean')
        self.assertTrue(self._by_carrier(shipment)['Liner']['eligible'])

    # ------------------------------------------------------------------
    # rating
    # ------------------------------------------------------------------

    def test_minimum_rating(self):
        self.env['ir.config_parameter'].set_float('freight_management_system.min_carrier_rating', 4.5)
        item = self._by_carrier(self._shipment('ocean'))['Liner']
        self.assertFalse(item['eligible'])
        self.assertIn("below the minimum", item['reasons'][0])
        self.env['ir.config_parameter'].set_float('freight_management_system.min_carrier_rating', 3.0)
        self.assertTrue(self._by_carrier(self._shipment('ocean'))['Liner']['eligible'])

    def test_missing_rating_warns_but_is_not_excluded(self):
        self.env['ir.config_parameter'].set_float('freight_management_system.min_carrier_rating', 4.5)
        self.liner.freight_rating = 0
        item = self._by_carrier(self._shipment('ocean'))['Liner']
        self.assertTrue(item['eligible'])
        self.assertIn("No rating recorded", item['warnings'])

    def test_preferred_carriers_come_first(self):
        self.flyer.freight_preferred = True
        order = [c['carrier'] for c in self._shipment('ocean')._freight_carrier_candidates()]
        self.assertEqual(order[0], self.flyer, "preferred first, even when not eligible")
        eligible = [c['carrier'] for c in self._shipment('ocean')._freight_carrier_candidates() if c['eligible']]
        self.assertEqual(eligible, [self.liner])

    # ------------------------------------------------------------------
    # sending
    # ------------------------------------------------------------------
    def test_default_request_only_asks_eligible_carriers(self):
        shipment = self._shipment('ocean')
        shipment.action_freight_request_quotes()
        self.assertEqual(shipment.freight_quote_ids.partner_id, self.liner)

    def test_manual_selection_cannot_add_a_carrier_outside_the_route(self):
        shipment = self._shipment('ocean')
        with self.assertRaisesRegex(UserError, "Flyer"):
            shipment._freight_request_quotes(carriers=self.liner | self.flyer)
        self.assertFalse(shipment.freight_quote_ids, "nothing is sent when one carrier is refused")
        # a carrier below the minimum rating is still allowed by hand: ratings never block
        self.env['ir.config_parameter'].set_float('freight_management_system.min_carrier_rating', 4.5)
        self.assertEqual(shipment._freight_request_quotes(carriers=self.liner).partner_id, self.liner)

    def test_console_options_flag_uncovered_carriers(self):
        shipment = self._shipment('ocean')
        opts = self.env['stock.picking'].freight_console_carrier_options(shipment.id)
        got = {c['name']: c for c in opts['sections'][0]['carriers']}
        self.assertTrue(got['Liner']['can_select'] and got['Liner']['selected'])
        self.assertFalse(got['Flyer']['can_select'] or got['Flyer']['selected'])
        self.assertIn("Does not serve", got['Flyer']['reasons'][0])
        self.liner.freight_country_ids = self.fr
        got = {c['name']: c for c in self.env['stock.picking'].freight_console_carrier_options(
            shipment.id)['sections'][0]['carriers']}
        self.assertFalse(got['Liner']['can_select'] or got['Liner']['selected'])
        self.assertIn("Does not cover the origin (India)", got['Liner']['reasons'])
        self.assertIn("Does not cover the destination (Netherlands)", got['Liner']['reasons'])

    def test_console_send_refuses_uncovered_carrier(self):
        shipment = self._shipment('ocean')
        with self.assertRaisesRegex(UserError, "Flyer"):
            self.env['stock.picking'].freight_console_send_requests(
                shipment.id, [{'leg_id': False, 'carrier_ids': [self.flyer.id]}])
        self.assertFalse(shipment.freight_quote_ids)

    def test_recorded_quote_needs_a_covering_carrier(self):
        shipment = self._shipment('ocean')
        Picking = self.env['stock.picking']
        with self.assertRaisesRegex(UserError, "Flyer"):
            Picking.freight_console_add_quote(shipment.id, self.flyer.id, 100)
        Picking.freight_console_add_quote(shipment.id, self.liner.id, 100)
        self.assertEqual(shipment.freight_quote_ids.partner_id, self.liner)
        names = [p['display_name'] for p in Picking.freight_console_search_partners(
            '', 'carrier', scope={'shipment_id': shipment.id})]
        self.assertEqual(names, ['Liner'])

    def test_non_carriers_are_never_asked(self):
        shipment = self._shipment('ocean')
        orders = shipment._freight_request_quotes(carriers=self.liner | self.customer)
        self.assertEqual(orders.partner_id, self.liner)

    def test_no_duplicate_request_and_later_selection(self):
        shipment = self._shipment('ocean')
        shipment._freight_request_quotes(carriers=self.liner)
        self.assertFalse(shipment._freight_request_quotes(carriers=self.liner), "already asked")
        self.assertFalse(shipment._freight_request_quotes(), "nobody eligible is left")
        # a carrier left out the first time can still be asked later
        second = self.env['res.partner'].create({
            'name': 'Second Liner', 'is_freight_carrier': True, 'freight_rating': 2.0,
            'freight_mode_ids': [Command.set(self.mode['ocean'].ids)]})
        later = shipment._freight_request_quotes(carriers=second)
        self.assertEqual(later.partner_id, second)
        self.assertEqual(len(shipment.freight_quote_ids), 2)
        # a declined request can be asked again
        shipment.freight_quote_ids.filtered(lambda q: q.partner_id == second).button_cancel()
        self.assertEqual(shipment._freight_request_quotes(carriers=second).partner_id, second)

    # ------------------------------------------------------------------
    # wizard
    # ------------------------------------------------------------------
    def _wizard(self, shipment, **ctx):
        Wizard = self.env['freight.quote.request.wizard'].with_context(default_picking_id=shipment.id, **ctx)
        return Wizard.create(Wizard.default_get(list(Wizard._fields)))

    def test_wizard_preticks_eligible_and_explains_the_rest(self):
        shipment = self._shipment('ocean')
        wizard = self._wizard(shipment)
        lines = {line.carrier_id.name: line for line in wizard.line_ids}
        self.assertTrue(lines['Liner'].selected)
        self.assertEqual(lines['Liner'].status, 'eligible')
        self.assertFalse(lines['Trucker'].selected)
        self.assertEqual(lines['Trucker'].status, 'excluded')
        self.assertIn("Does not serve Ocean", lines['Trucker'].reasons)
        lines['Flyer'].selected = True
        with self.assertRaises(UserError):
            wizard.action_send()
        lines['Flyer'].selected = False
        wizard.action_send()
        self.assertEqual(shipment.freight_quote_ids.partner_id, self.liner)

    def test_wizard_saved_through_the_form_keeps_every_line_field(self):
        """As the web client does it: read-only fields only travel when they are force_save."""
        shipment, legs = self._intermodal()
        form = Form(self.env['freight.quote.request.wizard'].with_context(default_picking_id=shipment.id))
        wizard = form.save()
        self.assertTrue(wizard.line_ids)
        self.assertTrue(all(wizard.line_ids.mapped('carrier_id')))
        self.assertEqual(wizard.line_ids.leg_id, legs, "every leg kept its carriers; the through lines have no leg")
        self.assertIn(True, wizard.line_ids.mapped('through'))
        self.assertTrue(all(wizard.line_ids.mapped('section')))
        wizard.action_send()
        self.assertEqual(legs[0].quote_ids.partner_id, self.trucker)

    def test_wizard_marks_asked_carriers_and_skips_them(self):
        shipment = self._shipment('ocean')
        shipment._freight_request_quotes(carriers=self.liner)
        wizard = self._wizard(shipment)
        line = wizard.line_ids.filtered(lambda rec: rec.carrier_id == self.liner)
        self.assertEqual(line.status, 'asked')
        self.assertFalse(line.selected)
        line.selected = True
        with self.assertRaises(UserError):
            wizard.action_send()
        self.assertEqual(len(shipment.freight_quote_ids), 1)

    def test_wizard_needs_a_selection(self):
        wizard = self._wizard(self._shipment('ocean'))
        wizard.line_ids.selected = False
        with self.assertRaises(UserError):
            wizard.action_send()

    # ------------------------------------------------------------------
    # intermodal: legs and whole journey
    # ------------------------------------------------------------------
    def _intermodal(self):
        shipment = self._shipment('intermodal')
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'origin_id': self.factory.id, 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'origin_id': self.port.id, 'dest_id': self.depot.id},
        ])
        return shipment, legs

    def test_each_leg_matches_its_own_mode_and_countries(self):
        shipment, legs = self._intermodal()
        truck_leg = self._by_carrier(shipment, legs[0])
        self.assertTrue(truck_leg['Trucker']['eligible'], "India -> India truck leg")
        self.assertFalse(truck_leg['Liner']['eligible'])
        sea_leg = self._by_carrier(shipment, legs[1])
        self.assertTrue(sea_leg['Liner']['eligible'])
        self.assertFalse(sea_leg['Trucker']['eligible'])

    def test_leg_without_partners_uses_the_shipment_ends(self):
        shipment, legs = self._intermodal()
        legs.write({'origin_id': False, 'dest_id': False})
        first = shipment._freight_quote_countries(legs[0])
        last = shipment._freight_quote_countries(legs[1])
        self.assertEqual(first, (self.india, self.env['res.country']), "only the first leg knows the origin")
        self.assertEqual(last, (self.env['res.country'], self.nl))

    def test_selection_is_independent_per_leg(self):
        shipment, legs = self._intermodal()
        shipment._freight_request_quotes(legs[0], self.trucker)
        shipment._freight_request_quotes(legs[1], self.liner)
        self.assertEqual(legs[0].quote_ids.partner_id, self.trucker)
        self.assertEqual(legs[1].quote_ids.partner_id, self.liner)
        # a carrier that does not serve the leg's mode cannot be asked on it
        with self.assertRaises(UserError):
            shipment._freight_request_quotes(legs[1], self.trucker)

    def test_through_request_suits_intermodal_or_every_leg_mode(self):
        shipment, _legs = self._intermodal()
        through = {c['carrier'].name: c for c in shipment._freight_carrier_candidates()}
        self.assertTrue(through['Chain']['eligible'], "serves Intermodal")
        self.assertFalse(through['Trucker']['eligible'])
        self.assertFalse(through['Liner']['eligible'])
        self.liner.freight_mode_ids |= self.mode['ftl']
        through = {c['carrier'].name: c for c in shipment._freight_carrier_candidates()}
        self.assertTrue(through['Liner']['eligible'], "serves every mode of the journey")

    def test_through_request_is_separate_from_the_legs(self):
        shipment, legs = self._intermodal()
        orders = shipment._freight_request_quotes(carriers=self.chain)
        self.assertFalse(orders.freight_leg_id)
        self.assertEqual(shipment.freight_quote_ids.partner_id, self.chain)
        self.assertFalse(legs.quote_ids)
        self.assertFalse(shipment._freight_request_quotes(carriers=self.chain), "no duplicate through request")

    def test_wizard_sections_per_leg_with_optional_through(self):
        shipment, legs = self._intermodal()
        wizard = self._wizard(shipment)
        self.assertEqual(sorted(set(wizard.line_ids.mapped('section'))),
                         sorted([legs[0].display_name, legs[1].display_name,
                                 "Whole shipment · one carrier for every leg"]))
        through = wizard.line_ids.filtered('through')
        self.assertFalse(any(through.mapped('selected')), "the through request is never ticked for you")
        leg1 = wizard.line_ids.filtered(lambda line: line.leg_id == legs[0])
        self.assertEqual(leg1.filtered('selected').carrier_id, self.trucker)
        wizard.action_send()
        self.assertEqual(legs[0].quote_ids.partner_id, self.trucker)
        self.assertEqual(legs[1].quote_ids.partner_id, self.liner)
        self.assertFalse(shipment.freight_quote_ids.filtered(lambda q: not q.freight_leg_id))

    def test_wizard_for_one_leg_and_for_the_whole_journey(self):
        shipment, legs = self._intermodal()
        one = self._wizard(shipment, default_leg_id=legs[1].id)
        self.assertEqual(set(one.line_ids.mapped('leg_id')), {legs[1]})
        self.assertFalse(one.line_ids.filtered('through'))
        whole = self._wizard(shipment, freight_through_only=True)
        self.assertTrue(all(whole.line_ids.mapped('through')))
        whole.line_ids.filtered(lambda line: line.carrier_id == self.chain).selected = True
        whole.action_send()
        self.assertEqual(shipment.freight_quote_ids.partner_id, self.chain)
        self.assertFalse(shipment.freight_quote_ids.freight_leg_id)

    def test_console_lists_carriers_per_section(self):
        shipment, legs = self._intermodal()
        data = self.env['stock.picking'].freight_console_carrier_options(shipment.id)
        self.assertEqual([s['leg_id'] for s in data['sections']], [legs[0].id, legs[1].id, False])
        self.assertEqual([s['through'] for s in data['sections']], [False, False, True])

        def by_name(section):
            return {c['name']: c for c in section['carriers']}
        truck = by_name(data['sections'][0])
        self.assertTrue(truck['Trucker']['selected'])
        self.assertFalse(truck['Liner']['selected'])
        self.assertEqual(truck['Liner']['status'], 'excluded')
        self.assertIn("Does not serve Ftl", " ".join(truck['Liner']['reasons']).replace("Truck FTL", "Ftl"))
        self.assertFalse(any(c['selected'] for c in data['sections'][2]['carriers']), "through is never ticked")
        self.assertIn('can_override', data)

    def test_console_options_for_one_leg_and_the_whole_journey(self):
        shipment, legs = self._intermodal()
        one = self.env['stock.picking'].freight_console_carrier_options(shipment.id, legs[1].id)
        self.assertEqual([s['leg_id'] for s in one['sections']], [legs[1].id])
        whole = self.env['stock.picking'].freight_console_carrier_options(shipment.id, False, True)
        self.assertEqual([s['through'] for s in whole['sections']], [True])

    def test_console_marks_asked_carriers(self):
        shipment = self._shipment('ocean')
        shipment._freight_request_quotes(carriers=self.liner)
        carriers = {c['name']: c for c in self.env['stock.picking'].freight_console_carrier_options(
            shipment.id)['sections'][0]['carriers']}
        self.assertEqual(carriers['Liner']['status'], 'asked')
        self.assertFalse(carriers['Liner']['selected'])
        self.assertFalse(carriers['Liner']['locked'])

    def test_console_sends_the_chosen_carriers_per_leg(self):
        shipment, legs = self._intermodal()
        Picking = self.env['stock.picking']
        result = Picking.freight_console_send_requests(shipment.id, [
            {'leg_id': legs[0].id, 'carrier_ids': [self.trucker.id], 'override_ids': []},
            {'leg_id': legs[1].id, 'carrier_ids': [self.liner.id], 'override_ids': []},
            {'leg_id': False, 'carrier_ids': [self.chain.id], 'override_ids': []},
        ])
        self.assertEqual(result, shipment.id)
        self.assertEqual(legs[0].quote_ids.partner_id, self.trucker)
        self.assertEqual(legs[1].quote_ids.partner_id, self.liner)
        self.assertEqual(shipment.freight_quote_ids.filtered(lambda q: not q.freight_leg_id).partner_id, self.chain)

    def test_console_send_needs_a_carrier_and_prevents_duplicates(self):
        shipment = self._shipment('ocean')
        Picking = self.env['stock.picking']
        with self.assertRaises(UserError):
            Picking.freight_console_send_requests(shipment.id, [{'leg_id': False, 'carrier_ids': []}])
        Picking.freight_console_send_requests(shipment.id, [{'leg_id': False, 'carrier_ids': [self.liner.id]}])
        with self.assertRaises(UserError):
            Picking.freight_console_send_requests(shipment.id, [{'leg_id': False, 'carrier_ids': [self.liner.id]}])
        self.assertEqual(len(shipment.freight_quote_ids), 1)

    # ------------------------------------------------------------------
    # migration and defaults
    # ------------------------------------------------------------------
    def test_new_carriers_serve_every_mode_by_default(self):
        partner = self.env['res.partner'].create({'name': 'Newcomer', 'is_freight_carrier': True})
        self.assertEqual(partner.freight_mode_ids, self.env['freight.transport.mode'].search([]))

    def test_migration_gives_existing_carriers_every_mode(self):
        legacy = self.env['res.partner'].create({'name': 'Legacy', 'is_freight_carrier': True,
                                                 'freight_country_ids': [Command.set(self.india.ids)]})
        configured = self.env['res.partner'].create({
            'name': 'Configured', 'is_freight_carrier': True, 'freight_mode_ids': [Command.set(self.mode['air'].ids)]})
        legacy.freight_mode_ids = False
        path = pathlib.Path(__file__).parent.parent / 'migrations' / '20.0.1.0.2' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('freight_post_migrate_1_0_2', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, '20.0.1.0.1')
        legacy.invalidate_recordset()
        self.assertEqual(legacy.freight_mode_ids, self.env['freight.transport.mode'].search([]))
        self.assertEqual(legacy.freight_country_ids, self.india, "country coverage is not touched")
        self.assertEqual(configured.freight_mode_ids, self.mode['air'], "a configured carrier is not changed")
        # nothing is silently excluded: the legacy carrier is eligible for any mode
        shipment = self._shipment('ltl', delivery=self.port)
        self.assertTrue(self._by_carrier(shipment)['Legacy']['eligible'])
