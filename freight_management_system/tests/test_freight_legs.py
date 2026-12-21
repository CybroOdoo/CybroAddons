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
import base64

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Datetime
from odoo.tests import TransactionCase, tagged

from .common import add_transport_doc, allow_booking, book_quote


@tagged('post_install', '-at_install')
class TestFreightLegs(TransactionCase):
    """Intermodal shipments: legs, per-leg quotes and costs, stage rollup, portal tracking."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.company.partner_id.country_id = env.ref('base.in')  # an Indian company: customs follows its border
        Partner = env['res.partner']
        # only our three carriers are asked for quotes
        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        cls.drayage = Partner.create({'name': 'Drayage Co', 'is_freight_carrier': True, 'is_company': True})
        cls.ocean = Partner.create({'name': 'Blue Ocean Line', 'is_freight_carrier': True, 'is_company': True})
        cls.last_mile = Partner.create({'name': 'Last Mile Haulage', 'is_freight_carrier': True, 'is_company': True})
        cls.customer = Partner.create({'name': 'Exporter Ltd', 'is_company': True})
        cls.factory = Partner.create({'name': 'Factory', 'city': 'Springfield'})
        cls.port_a = Partner.create({'name': 'Port A', 'city': 'Portville'})
        cls.port_b = Partner.create({'name': 'Port B', 'city': 'Harbor City'})
        cls.warehouse = Partner.create({'name': 'Warehouse', 'city': 'Shelbyville'})
        cls.product = env['product.product'].create({
            'name': 'Container load', 'type': 'consu', 'is_storable': False, 'weight': 400, 'volume': 1.5,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id})
        cls.Picking = env['stock.picking']
        cls.shipment = cls._new_shipment()

    @classmethod
    def _new_shipment(cls, mode='intermodal'):
        shipment_id = cls.Picking.freight_console_save(False, {
            'customer_id': cls.customer.id, 'pickup_id': cls.factory.id, 'delivery_id': cls.warehouse.id,
            'mode': mode, 'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': cls.product.id, 'qty': 2, 'weight': 800, 'volume': 3}],
        })
        return cls.Picking.browse(shipment_id)

    def _add_legs(self, shipment=None):
        shipment = shipment or self.shipment
        Leg = self.env['freight.leg']
        return Leg.create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port_a.id,
             'planned_end': '2027-03-02 12:00:00'},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.port_b.id,
             'planned_end': '2027-03-20 12:00:00'},
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.warehouse.id,
             'planned_end': '2027-03-22 12:00:00'},
        ])

    def _book(self, leg, carrier, amount):
        """Quote the leg (asking every carrier) and book `carrier` at `amount`."""
        if not leg.quote_ids:
            leg.action_request_quotes()
        quote = leg.quote_ids.filtered(lambda q: q.partner_id == carrier)
        quote.freight_quote_amount = amount
        book_quote(quote)
        return quote

    def _book_all(self, legs):
        # an ocean leg means customs: the declaration is on file before the cargo starts to move
        add_transport_doc(legs[0].picking_id)  # the carriers' receipts: the cargo is not on its way without them
        legs[0].picking_id.write({'freight_customs_file': base64.b64encode(b'%PDF-1.4 customs').decode(),
                                  'freight_customs_filename': 'customs.pdf'})
        return [self._book(legs[0], self.drayage, 1000.0),
                  self._book(legs[1], self.ocean, 5000.0),
                  self._book(legs[2], self.last_mile, 800.0)]

    def test_customer_options_for_a_leg_by_leg_shipment(self):
        shipment = self._new_shipment()
        legs = self._add_legs(shipment)
        shipment.freight_budget_currency_id = shipment.company_id.currency_id
        self.assertFalse(shipment._freight_option_cards(), "nothing is priced yet")
        for leg, amount in zip(legs, (1000.0, 5000.0, 800.0)):
            leg.action_request_quotes()
            quote = leg.quote_ids.sorted('id')[:1]
            quote.freight_quote_amount = amount
            quote.freight_transit_days = 2
            quote.freight_quote_margin = 100.0
        cards = shipment._freight_option_cards()
        self.assertEqual([c.key for c in cards], ['legs'])
        self.assertAlmostEqual(cards[0].freight_customer_price, 6800.0 + 300.0, delta=0.5)
        self.assertEqual(cards[0].freight_lead_time, 6)
        self.assertEqual(len(cards[0].quotes), 3)
        self.assertEqual(shipment._freight_options_page_state(), 'open')
        shipment.freight_console_options_link(shipment.id)
        shipment.action_freight_customer_choose('legs', 'Sam', 'Please')
        self.assertEqual(shipment.freight_chosen_option, 'legs')
        self.assertEqual(shipment._freight_chosen_quotes(), cards[0].quotes)
        self.assertTrue(shipment._console_options_choice()['carrier'])
        sheet = self.env['ir.actions.report']._render_qweb_html(
            'freight_management_system.report_freight_options', shipment.ids)[0].decode()
        self.assertIn('A carrier for each of the 3 legs', sheet)

    def test_several_carriers_per_leg_give_the_customer_a_real_choice(self):
        shipment = self._new_shipment()
        legs = self._add_legs(shipment)
        shipment.freight_budget_currency_id = shipment.company_id.currency_id
        fast = self.env['purchase.order']
        for leg in legs:
            leg.action_request_quotes()
            cheap, quick = leg.quote_ids.sorted('id')[:2]
            self.assertTrue(quick, "two carriers were asked for every leg")
            cheap.write({'freight_quote_amount': 1000.0, 'freight_transit_days': 5, 'freight_quote_margin': 100.0})
            quick.write({'freight_quote_amount': 1500.0, 'freight_transit_days': 1, 'freight_quote_margin': 100.0})
            fast |= quick
        cards = {c.key: c for c in shipment._freight_option_cards()}
        self.assertIn('legs', cards)
        self.assertIn('legs_fast', cards)
        self.assertEqual(cards['legs_fast'].quotes, fast)
        self.assertLess(cards['legs'].freight_customer_price, cards['legs_fast'].freight_customer_price)
        self.assertLess(cards['legs_fast'].freight_lead_time, cards['legs'].freight_lead_time)
        shipment.action_freight_customer_choose('legs_fast', 'Sam')
        self.assertEqual(shipment._freight_chosen_quotes(), fast)

    # ------------------------------------------------------------------
    # legs
    # ------------------------------------------------------------------
    def test_legs_follow_each_other(self):
        legs = self._add_legs()
        self.assertEqual(legs.mapped('sequence'), [10, 20, 30])
        self.assertEqual(legs.mapped('name'), ['Leg 1', 'Leg 2', 'Leg 3'])
        self.assertEqual(legs[0].origin_id, self.factory, "the first leg starts at the pickup address")
        self.assertEqual(legs[1].origin_id, self.port_a, "a leg starts where the previous one ended")
        self.assertEqual(legs[2].origin_id, self.port_b)
        self.assertEqual(legs[1].route, 'Portville → Harbor City')
        self.assertEqual(legs[1].ref_label, 'Bill of Lading no.', "reuses the mode's tracking label")
        self.assertEqual(legs[0].ref_label, 'PRO number')
        self.assertEqual(self.shipment.freight_leg_count, 3)
        self.assertEqual(self.shipment.freight_current_leg_id, legs[0])
        self.assertEqual(self.shipment.freight_leg_summary, 'Truck FTL → Ocean → Truck FTL')
        self.assertEqual(self.shipment.freight_eta, Datetime.to_datetime('2027-03-22 12:00:00'),
                         "the ETA is the arrival of the last leg")

    def test_only_intermodal_shipments_have_legs(self):
        ftl = self._new_shipment('ftl')
        with self.assertRaises(ValidationError):
            self.env['freight.leg'].create({'picking_id': ftl.id, 'mode': 'ftl'})
        self._add_legs()
        with self.assertRaises(ValidationError):
            self.shipment.freight_mode = 'ocean'

    def test_leg_dates_are_checked(self):
        with self.assertRaises(ValidationError):
            self.env['freight.leg'].create({
                'picking_id': self.shipment.id, 'mode': 'ftl',
                'planned_start': '2027-03-05 10:00:00', 'planned_end': '2027-03-04 10:00:00'})

    def test_unbooked_legs_can_be_deleted_booked_legs_cannot(self):
        legs = self._add_legs()
        self._book(legs[0], self.drayage, 900.0)
        with self.assertRaises(UserError):
            legs[0].unlink()
        legs[2].unlink()
        self.assertEqual(self.shipment.freight_leg_count, 2)

    # ------------------------------------------------------------------
    # quotes and purchase orders
    # ------------------------------------------------------------------
    def test_quotes_are_per_leg(self):
        legs = self._add_legs()
        legs[1].action_request_quotes()
        quotes = self.shipment.freight_quote_ids
        self.assertEqual(len(quotes), 3, "one RFQ per carrier, for the ocean leg only")
        self.assertEqual(quotes.freight_leg_id, legs[1])
        self.assertEqual(quotes.freight_shipment_id, self.shipment)
        self.assertEqual(legs[1].stage, 'quoting')
        self.assertEqual(legs[0].stage, 'draft')
        # asking again for the same leg has nothing left to ask
        with self.assertRaises(UserError):
            legs[1].action_request_quotes()
        # the shipment-level button asks for every leg that is not booked yet (not leg 2: already asked)
        self.shipment.action_freight_request_quotes()
        self.assertEqual(len(legs[0].quote_ids), 3)
        self.assertEqual(len(legs[1].quote_ids), 3)
        self.assertEqual(len(legs[2].quote_ids), 3)
        self.assertEqual(self.shipment.freight_stage, 'quoting')

    def test_quote_needs_a_leg_of_its_own_shipment(self):
        legs = self._add_legs()
        other = self._new_shipment()
        with self.assertRaises(ValidationError):
            self.env['purchase.order'].create({
                'partner_id': self.drayage.id, 'freight_shipment_id': other.id, 'freight_leg_id': legs[0].id})
        order = self.env['purchase.order'].create({'partner_id': self.drayage.id, 'freight_leg_id': legs[0].id})
        self.assertEqual(order.freight_shipment_id, self.shipment, "the shipment follows the leg")

    def test_quote_tags_compete_within_a_leg(self):
        legs = self._add_legs()
        legs[0].action_request_quotes()
        legs[1].action_request_quotes()
        for quote, amount in zip(legs[0].quote_ids, (900.0, 1100.0, 1300.0)):
            quote.freight_quote_amount = amount
        # a cheap price on another leg must not take the "cheapest" tag away
        for quote in legs[1].quote_ids:
            quote.freight_quote_amount = 50.0
        tags = {q.freight_quote_amount: q.freight_quote_tag for q in legs[0].quote_ids}
        self.assertEqual(tags[900.0], 'cheapest')

    def test_booking_cancels_only_competing_quotes_of_the_same_leg(self):
        legs = self._add_legs()
        legs[0].action_request_quotes()
        legs[1].action_request_quotes()
        booked = self._book(legs[0], self.drayage, 1000.0)
        self.assertEqual(booked.state, 'purchase')
        self.assertEqual(set((legs[0].quote_ids - booked).mapped('state')), {'cancel'})
        self.assertTrue(all(q.state in ('draft', 'sent') for q in legs[1].quote_ids),
                        "the ocean leg's requests stay open")
        self.assertEqual(legs[0].carrier_id, self.drayage)
        self.assertEqual(legs[0].stage, 'booked')
        # a leg is booked once
        other = (legs[0].quote_ids - booked)[:1]
        other.state = 'draft'
        other.freight_quote_amount = 500.0
        with self.assertRaises(UserError):
            other.action_freight_book()

    def test_costs_are_kept_per_leg_and_summed_on_the_shipment(self):
        legs = self._add_legs()
        self.assertFalse(self.shipment.freight_fully_booked)
        self._book(legs[0], self.drayage, 1000.0)
        self._book(legs[1], self.ocean, 5000.0)
        self.assertEqual((legs[0].cost, legs[1].cost, legs[2].cost), (1000.0, 5000.0, 0.0))
        self.assertEqual(self.shipment.freight_cost, 6000.0)
        self.assertFalse(self.shipment.freight_fully_booked, "the last leg still has no carrier")
        self.assertEqual(self.shipment.freight_stage, 'draft', "booked needs every leg booked")
        self._book(legs[2], self.last_mile, 800.0)
        self.assertEqual(legs.mapped('cost'), [1000.0, 5000.0, 800.0])
        self.assertEqual(self.shipment.freight_cost, 6800.0, "the total is the sum of the booked leg costs")
        self.assertTrue(self.shipment.freight_fully_booked)
        self.assertEqual(self.shipment.freight_stage, 'booked')
        self.assertEqual(set(self.shipment.freight_carrier_ids.ids),
                         {self.drayage.id, self.ocean.id, self.last_mile.id})
        self.assertEqual(self.shipment.freight_carrier_id, self.drayage, "the carrier of the current leg")

    # ------------------------------------------------------------------
    # one customer quotation, profitability
    # ------------------------------------------------------------------
    def test_one_customer_quotation_and_margin_from_all_legs(self):
        legs = self._add_legs()
        self._book(legs[0], self.drayage, 1000.0)
        self._book(legs[1], self.ocean, 5000.0)
        with self.assertRaises(UserError):
            self.shipment.action_freight_create_customer_quote()
        self._book(legs[2], self.last_mile, 800.0)
        self.shipment.action_freight_create_customer_quote()
        order = self.shipment.freight_sale_id
        self.assertEqual(len(order.order_line), 1, "one consolidated quotation line for the whole shipment")
        self.assertEqual(order.order_line.price_unit, 6800.0, "starts from the cost of all legs")
        order.order_line.price_unit = 8500.0
        self.assertEqual(self.shipment.freight_price, 8500.0)
        self.assertEqual(self.shipment.freight_cost, 6800.0)
        self.assertEqual(self.shipment.freight_margin, 1700.0, "price minus the total leg costs")

    # ------------------------------------------------------------------
    # stage rollup
    # ------------------------------------------------------------------
    def test_shipment_stage_follows_the_legs(self):
        legs = self._add_legs()
        self._book_all(legs)
        shipment = self.shipment
        # a leg cannot start before the previous one has arrived
        with self.assertRaises(UserError):
            legs[1].action_set_stage('picked_up')
        # the stage of a shipment with legs cannot be written by hand
        with self.assertRaises(UserError):
            shipment.freight_stage = 'in_transit'

        legs[0].action_set_stage('confirmed')
        self.assertEqual(shipment.freight_stage, 'booked', "the others are only booked")
        legs[0].action_advance()
        self.assertEqual((legs[0].stage, shipment.freight_stage), ('picked_up', 'picked_up'))
        self.assertTrue(legs[0].date_start)
        legs[0].action_advance()
        self.assertEqual(shipment.freight_stage, 'in_transit')
        self.assertEqual(legs[0]._freight_next_stage(), 'delivered', "out for delivery is for the last leg only")
        legs[0].action_advance()
        self.assertTrue(legs[0].date_end)
        self.assertEqual(shipment.freight_current_leg_id, legs[1])
        self.assertEqual(shipment.freight_stage, 'in_transit', "in transit between legs")
        self.assertEqual(shipment.freight_carrier_id, self.ocean)

        legs[1].action_set_stage('confirmed')
        legs[1].action_set_stage('picked_up')
        self.assertEqual(shipment.freight_stage, 'in_transit', "only the last leg shows pickup / delivery stages")
        legs[1].action_set_stage('delivered')
        self.assertEqual(shipment.freight_current_leg_id, legs[2])
        legs[2].action_set_stage('confirmed')
        self.assertEqual(shipment.freight_stage, 'in_transit')
        legs[2].action_set_stage('in_transit')
        legs[2].action_set_stage('out_for_delivery')
        self.assertEqual(shipment.freight_stage, 'out_for_delivery')
        self.assertNotEqual(shipment.state, 'done')
        legs[2].action_set_stage('delivered')
        self.assertEqual(shipment.freight_stage, 'delivered')
        self.assertEqual(shipment.state, 'done', "the transfer is validated when the last leg arrives")
        self.assertTrue(shipment.freight_date_in_transit)

    def test_a_leg_needs_a_carrier_and_cannot_go_back(self):
        legs = self._add_legs()
        with self.assertRaises(UserError):
            legs[0].action_set_stage('booked')
        legs[0].carrier_id = self.drayage
        with self.assertRaisesRegex(UserError, "has not accepted"):
            legs[0].action_set_stage('confirmed')  # the customer has not accepted the quotation
        allow_booking(self.shipment)
        legs[0].action_set_stage('confirmed')
        with self.assertRaises(UserError):
            legs[0].action_set_stage('booked')

    def test_shipment_buttons_move_the_current_leg(self):
        legs = self._add_legs()
        self._book_all(legs)
        self.shipment.action_freight_carrier_confirmed()
        self.assertEqual(legs[0].stage, 'confirmed')
        self.shipment.action_freight_advance_leg()
        self.assertEqual(legs[0].stage, 'picked_up')

    # ------------------------------------------------------------------
    # carrier portal: updates apply to the relevant leg
    # ------------------------------------------------------------------
    def test_portal_tracking_updates_the_leg(self):
        legs = self._add_legs()
        quotes = self._book_all(legs)
        ocean_job, truck_job = quotes[1], quotes[0]
        self.assertEqual(ocean_job._freight_portal_status(), 'booked')
        # the ocean carrier cannot start before the first leg has arrived
        self.assertNotIn('picked_up', list(ocean_job._freight_portal_next_stages()))
        self.assertEqual(ocean_job._freight_portal_next_stages(), ['confirmed'])
        ocean_job.freight_portal_set_stage('confirmed', self.ocean)
        self.assertEqual(legs[1].stage, 'confirmed')
        self.assertEqual(legs[0].stage, 'booked', "other legs are untouched")
        self.assertEqual(ocean_job._freight_portal_next_stages(), [])

        # tracking goes to the leg, not the shipment
        ocean_job.freight_portal_update_tracking('2027-03-21T10:30', 'BL-998877', self.ocean)
        self.assertEqual(legs[1].tracking_ref, 'BL-998877')
        self.assertEqual(legs[1].planned_end, Datetime.to_datetime('2027-03-21 10:30:00'))
        self.assertFalse(self.shipment.freight_tracking_ref, "the shipment shows the current leg, still leg 1")
        self.assertFalse(legs[0].tracking_ref)
        truck_job.freight_portal_update_tracking(None, 'PRO-1', self.drayage)
        self.assertEqual(self.shipment.freight_tracking_ref, 'PRO-1')

        # once the truck delivers, the ocean carrier can move on and the shipment shows its reference
        for stage in ('confirmed', 'picked_up', 'in_transit', 'delivered'):
            truck_job.freight_portal_set_stage(stage, self.drayage)
        self.assertEqual(self.shipment.freight_tracking_ref, 'BL-998877')
        self.assertEqual(ocean_job._freight_portal_next_stages(), ['picked_up'])
        ocean_job.freight_portal_set_stage('picked_up', self.ocean)
        self.assertEqual(ocean_job._freight_portal_next_stages(), ['in_transit'])
        self.assertEqual(self.shipment.freight_eta, Datetime.to_datetime('2027-03-22 12:00:00'))
        # the truck job is finished
        self.assertEqual(truck_job._freight_portal_status(), 'done')
        self.assertTrue(truck_job.freight_job_delivered)
        self.assertFalse(ocean_job.freight_job_delivered)

    def test_portal_bills_are_per_leg(self):
        legs = self._add_legs()
        quotes = self._book_all(legs)
        # the same carrier on two legs must not mix up their bills
        self.Picking.freight_console_carrier_bill(self.shipment.id, 1000.0, quote_id=quotes[0].id)
        self.assertEqual(len(quotes[0]._freight_portal_bills()), 1)
        self.assertFalse(quotes[1]._freight_portal_bills())
        self.assertFalse(quotes[0]._freight_portal_can_bill())
        self.assertTrue(quotes[1]._freight_portal_can_bill())
        with self.assertRaises(UserError):
            self.Picking.freight_console_carrier_bill(self._new_shipment().id, None, quote_id=quotes[1].id)

    # ------------------------------------------------------------------
    # console
    # ------------------------------------------------------------------
    def test_console_payload_has_the_legs(self):
        legs = self._add_legs()
        data = self.Picking.freight_console_read(self.shipment.id)
        self.assertEqual(len(data['legs']), 3)
        self.assertEqual(data['legs'][1]['mode'], 'ocean')
        self.assertEqual(data['legs'][1]['ref_label'], 'Bill of Lading no.')
        self.assertFalse(data['fully_booked'])
        self.assertEqual(data['next_action']['step'], 'quotes')
        self.assertEqual(data['next_action']['method'], 'freight_console_request_quotes')
        self.Picking.freight_console_request_quotes(self.shipment.id, legs[0].id)
        data = self.Picking.freight_console_read(self.shipment.id)
        self.assertEqual(len(data['legs'][0]['quotes']), 3)
        self.assertEqual(data['legs'][0]['quotes'][0]['leg_id'], legs[0].id)
        self.assertFalse(data['legs'][1]['quotes'])
        self.assertEqual(data['quotes'][0]['leg_id'], legs[0].id)
        # recording a quote by phone needs a leg
        with self.assertRaises(UserError):
            self.Picking.freight_console_add_quote(self.shipment.id, self.ocean.id, 4000)
        self.Picking.freight_console_add_quote(self.shipment.id, self.ocean.id, 4000, 20, legs[1].id)
        self.assertEqual(legs[1].quote_count, 1)
        # legs are edited from the console too
        self.Picking.freight_console_save_leg(self.shipment.id, legs[2].id, {'tracking_ref': 'PRO-9', 'mode': 'ltl'})
        self.assertEqual((legs[2].tracking_ref, legs[2].mode), ('PRO-9', 'ltl'))
        new_id = self.Picking.freight_console_save_leg(self.shipment.id, False, {'mode': 'rail'})
        self.assertEqual(new_id, self.shipment.id)
        self.assertEqual(self.shipment.freight_leg_count, 4)
        self.Picking.freight_console_remove_leg(self.shipment.id, self.shipment.freight_leg_ids[-1].id)
        self.assertEqual(self.shipment.freight_leg_count, 3)
        row = self.shipment._console_row()
        self.assertEqual(row['leg_count'], 3)
        self.assertIn('Leg 1 of 3', row['leg_label'])

    def test_console_dispatch_moves_the_current_leg(self):
        legs = self._add_legs()
        self._book_all(legs)
        # the customer's OK comes before dispatch in the console's guidance
        self.shipment.action_freight_create_customer_quote()
        self.shipment.freight_sale_id.action_confirm()
        self.Picking.freight_console_set_stage(self.shipment.id, 'confirmed')
        self.assertEqual(legs[0].stage, 'confirmed')
        self.Picking.freight_console_leg_stage(self.shipment.id, legs[0].id)
        self.assertEqual(legs[0].stage, 'picked_up')
        data = self.Picking.freight_console_read(self.shipment.id)
        self.assertEqual(data['next_action']['stage'], 'in_transit')
        self.assertIn('Leg 1', data['next_action']['label'])

    # ------------------------------------------------------------------
    # backward compatibility: a shipment without legs works as before
    # ------------------------------------------------------------------
    def test_shipment_without_legs_is_unchanged(self):
        ftl = self._new_shipment('ftl')
        self.assertEqual((ftl.freight_leg_count, ftl.freight_fully_booked), (0, False))
        ftl.action_freight_request_quotes()
        quotes = ftl.freight_quote_ids
        self.assertEqual(len(quotes), 3)
        self.assertFalse(quotes.freight_leg_id)
        self.assertEqual(ftl.freight_stage, 'quoting')
        quote = quotes.filtered(lambda q: q.partner_id == self.drayage)
        quote.freight_quote_amount = 1234.0
        book_quote(quote)
        self.assertEqual(ftl.freight_stage, 'booked')
        self.assertEqual(ftl.freight_carrier_id, self.drayage)
        self.assertEqual(ftl.freight_cost, 1234.0)
        self.assertTrue(ftl.freight_fully_booked)
        self.assertEqual(set((quotes - quote).mapped('state')), {'cancel'})
        ftl.action_freight_create_customer_quote()
        self.assertEqual(ftl.freight_sale_id.order_line.price_unit, 1234.0)
        # the stage is still moved by hand, and the buttons set it directly
        ftl.action_freight_carrier_confirmed()
        self.assertEqual(ftl.freight_stage, 'confirmed')
        ftl.freight_stage = 'picked_up'
        self.assertEqual(ftl.freight_stage, 'picked_up')
        # the quote's job is the shipment
        self.assertEqual(quote._freight_portal_status(), 'booked')
        self.assertEqual(quote._freight_portal_next_stages(), ['in_transit'])
        quote.freight_portal_update_tracking('2027-04-02T09:00', 'PRO-42', self.drayage)
        self.assertEqual(ftl.freight_tracking_ref, 'PRO-42')
        self.assertEqual(ftl.freight_eta, Datetime.to_datetime('2027-04-02 09:00:00'))
        data = self.Picking.freight_console_read(ftl.id)
        self.assertEqual(data['legs'], [])
        self.assertTrue(data['fully_booked'])

    def test_intermodal_shipment_without_legs_is_unchanged(self):
        shipment = self._new_shipment('intermodal')
        shipment.action_freight_request_quotes()
        self.assertFalse(shipment.freight_quote_ids.freight_leg_id)
        with self.assertRaises(UserError):
            shipment.freight_stage = 'booked'  # a carrier is booked first
        shipment.freight_carrier_id = self.drayage
        shipment.freight_stage = 'booked'
        self.assertEqual(shipment.freight_stage, 'booked')

    def test_cargo_is_needed_before_booking(self):
        shipment_id = self.Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.factory.id, 'delivery_id': self.warehouse.id,
            'mode': 'intermodal', 'pickup_date': '2027-03-01 08:00:00'})
        shipment = self.Picking.browse(shipment_id)
        self.assertFalse(shipment.move_ids)
        leg = self.env['freight.leg'].create({'picking_id': shipment.id, 'mode': 'ftl', 'carrier_id': self.drayage.id})
        leg.action_request_quotes()
        quote = leg.quote_ids.filtered(lambda q: q.partner_id == self.drayage)
        quote.freight_quote_amount = 500.0
        with self.assertRaises(UserError):
            quote.action_freight_book()
        with self.assertRaises(UserError):
            leg.action_set_stage('booked')
        # a plain shipment cannot be moved past quoting without cargo either
        ftl = self.Picking.browse(self.Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.factory.id, 'delivery_id': self.warehouse.id,
            'mode': 'ftl'}))
        with self.assertRaises(UserError):
            ftl.freight_stage = 'booked'
        # with cargo the booking goes through
        self.Picking.freight_console_save(shipment.id, {
            'cargo': [{'product_id': self.product.id, 'qty': 1, 'weight': 100, 'volume': 1}]})
        book_quote(quote)
        self.assertEqual(leg.stage, 'booked')

    def test_legs_have_places_and_partners(self):
        legs = self._add_legs()
        # a place and a partner are two different things; the place is not copied from the partner
        self.assertFalse(legs[0].origin_place)
        legs[0].dest_place = 'Port of Portville'
        self.assertEqual(legs[0].dest_id, self.port_a, "the partner at the destination is kept apart")
        self.assertEqual(legs[0].route, 'Springfield → Port of Portville', "the place wins over the partner's town")
        self.assertEqual(legs[1].route, 'Portville → Harbor City', "no place: the partner's town")
        new = self.env['freight.leg'].create({'picking_id': self.shipment.id, 'mode': 'rail', 'dest_place': 'Dry Port'})
        self.assertEqual(new.origin_id, self.warehouse, "a leg starts where the previous one ended")
        # a place picked on the map gives the partner at that place
        place = {'name': 'Terminal 9', 'label': 'Terminal 9, Rotterdam, NL', 'city': 'Rotterdam',
                 'country_code': 'NL', 'street': '', 'zip': '', 'state': '', 'lat': 51.9, 'lon': 4.4}
        self.Picking.freight_console_save_leg(
            self.shipment.id, legs[2].id, {'dest_place': place['label'], 'dest_place_data': place, 'dest_id': False})
        self.assertEqual(legs[2].dest_id.name, 'Terminal 9')
        self.assertEqual(legs[2].dest_place, 'Terminal 9, Rotterdam, NL')
        data = self.Picking.freight_console_read(self.shipment.id)
        self.assertEqual(data['legs'][2]['dest_place'], 'Terminal 9, Rotterdam, NL')
        self.assertEqual(data['legs'][2]['destination']['name'], 'Terminal 9')

    def _price(self, quote_scope, carrier, amount, days=0):
        """Set the price of the carrier's request on a leg, or on the whole shipment (scope = shipment)."""
        quotes = quote_scope.quote_ids if quote_scope._name == 'freight.leg' else \
            quote_scope.freight_quote_ids.filtered(lambda q: not q.freight_leg_id)
        quote = quotes.filtered(lambda q: q.partner_id == carrier)
        quote.write({'freight_quote_amount': amount, 'freight_transit_days': days})
        return quote

    def test_whole_shipment_offer_against_legs(self):
        legs = self._add_legs()
        self.shipment.action_freight_request_quotes()
        through = self.shipment.freight_quote_ids.filtered(lambda q: not q.freight_leg_id)
        self.assertEqual(len(through), 3, "every carrier may also quote the whole journey")
        self.assertFalse(self.shipment._freight_options(), "nothing is priced yet")
        # by leg: 1000 + 5000 + 800 = 6800; one carrier for the lot: 6500
        self._price(legs[0], self.drayage, 1000)
        self._price(legs[1], self.ocean, 5000)
        self._price(legs[2], self.last_mile, 800)
        options = {o['kind']: o for o in self.shipment._freight_options()}
        self.assertEqual(options['legs']['cost'], 6800.0)
        self.assertTrue(options['legs']['complete'])
        self.assertFalse(options['legs']['margin'], "no customer price yet")
        self._price(self.shipment, self.ocean, 6500, days=20)
        options = {o['kind']: o for o in self.shipment._freight_options()}
        self.assertEqual(options['through']['cost'], 6500.0)
        self.assertTrue(options['through']['best'])
        self.assertFalse(options['legs']['best'])
        # a customer price makes the margin of each offer visible
        self.shipment.freight_sale_id = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [(0, 0, {'product_id': self.env.ref('freight_management_system.product_charge_line_haul').id,
                                   'product_uom_qty': 1, 'price_unit': 8000})]})
        options = {o['kind']: o for o in self.shipment._freight_options()}
        self.assertEqual(options['through']['margin'], 1500.0)
        self.assertEqual(options['legs']['margin'], 1200.0)
        # the console shows the same comparison
        data = self.Picking.freight_console_read(self.shipment.id)
        self.assertEqual({o['kind'] for o in data['options']}, {'through', 'legs'})
        self.assertIn('Select the best offer', data['next_action']['label'])

        # the best one is only selected until the customer accepts: nothing is booked or cancelled
        self.shipment.action_freight_book_option()
        self.assertTrue(self.shipment.freight_fully_selected)
        self.assertFalse(self.shipment.freight_fully_booked)
        self.assertTrue(data['options'] and all(o['quotes'] for o in self.shipment._freight_options()))
        self.assertTrue(self.shipment.freight_quote_ids.filtered(lambda q: q.state in ('draft', 'sent')))
        self.assertEqual(self.shipment.freight_sale_id.order_line.price_unit, 8000.0, "a price typed by hand stays")
        # the customer accepts: one carrier takes every leg, the rest is cancelled
        self.shipment.freight_sale_id.action_confirm()
        self.assertTrue(self.shipment.freight_fully_booked)
        self.assertEqual(self.shipment.freight_cost, 6500.0)
        self.assertEqual(self.shipment.freight_margin, 1500.0)
        self.assertEqual(legs.carrier_id, self.ocean)
        self.assertEqual(set(legs.mapped('stage')), {'booked'})
        self.assertEqual(set(legs.mapped('cost')), {0.0}, "the price belongs to the whole shipment")
        open_quotes = self.shipment.freight_quote_ids.filtered(lambda q: q.state in ('draft', 'sent'))
        self.assertFalse(open_quotes, "the other offers are cancelled")
        with self.assertRaises(UserError):
            legs[0].quote_ids[:1].action_freight_book()
        bill = self.Picking.freight_console_read(self.shipment.id)['billing']['through']
        self.assertEqual(bill['cost'], 6500.0)
        self.assertTrue(bill['can_bill'])

    def test_legs_offer_wins_when_cheaper(self):
        legs = self._add_legs()
        self.shipment.action_freight_request_quotes()
        self._price(legs[0], self.drayage, 700)
        self._price(legs[1], self.ocean, 4000)
        self._price(legs[2], self.last_mile, 500)
        self._price(self.shipment, self.ocean, 6500)
        options = {o['kind']: o for o in self.shipment._freight_options()}
        self.assertTrue(options['legs']['best'], "5200 for three legs beats 6500 for the whole journey")
        self.shipment.action_freight_book_option()  # selects: the customer has not accepted yet
        self.assertEqual(self.shipment.freight_cost, 5200.0, "the carrier cost is the selected quotes' cost")
        self.assertEqual(self.shipment._freight_selected_cost(), 5200.0)
        self.shipment.action_freight_create_customer_quote()
        self.assertEqual(self.shipment.freight_sale_id.order_line.price_unit, 5200.0)
        self.shipment.action_freight_customer_accepted()
        self.assertEqual(self.shipment.freight_cost, 5200.0)
        self.assertEqual(legs.mapped('carrier_id'), self.drayage | self.ocean | self.last_mile)
        # a whole-shipment booking is no longer possible once legs are booked one by one
        self.assertFalse(self.shipment.freight_quote_ids.filtered(lambda q: not q.freight_leg_id and q.state == 'purchase'))

    def test_incomplete_legs_cannot_be_booked(self):
        legs = self._add_legs()
        self.shipment.action_freight_request_quotes()
        self._price(legs[0], self.drayage, 700)
        options = {o['kind']: o for o in self.shipment._freight_options()}
        self.assertFalse(options['legs']['complete'])
        self.assertEqual(options['legs']['missing'], 2)
        with self.assertRaises(UserError):
            self.shipment.action_freight_book_option()
        with self.assertRaises(UserError):
            self.shipment.action_freight_book_option('legs')
