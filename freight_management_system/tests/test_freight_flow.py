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
from unittest.mock import patch

from odoo.api import Environment
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase, allow_booking, move_to_stage


@tagged('post_install', '-at_install')
class TestFreightFlow(FreightDgCase):
    """The business order: select a carrier rate -> quote the customer -> the customer accepts -> book the carrier
    -> carrier confirmed -> pickup ... -> delivered -> invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cheap = cls._carrier('Flow Cheap Haulage', modes=('ftl',))
        cls.dear = cls._carrier('Flow Dear Haulage', modes=('ftl',))
        cls.manager = new_test_user(cls.env, 'flow_mgr', groups='base.group_user,stock.group_stock_manager,'
                                    'sales_team.group_sale_salesman,purchase.group_purchase_user')
        cls.clerk = new_test_user(cls.env, 'flow_clerk', groups='base.group_user,stock.group_stock_user,'
                                  'purchase.group_purchase_user')

    def _quoted(self):
        """A shipment with two carrier quotes (1000 and 1200), nothing selected yet."""
        shipment = self._shipment([(self.furniture, 5)])
        shipment.freight_payment_option = 'delivery'
        Picking = self.env['stock.picking']
        Picking.freight_console_add_quote(shipment.id, self.cheap.id, 1000)
        Picking.freight_console_add_quote(shipment.id, self.dear.id, 1200)
        quotes = shipment.freight_quote_ids
        return shipment, quotes.filtered(lambda q: q.partner_id == self.cheap), quotes.filtered(
            lambda q: q.partner_id == self.dear)

    def _line_haul(self, shipment):
        product = self.env.ref('freight_management_system.product_charge_line_haul')
        return shipment.freight_sale_id.order_line.filtered(lambda line: line.product_id == product)

    # ---- A1: select, quote, accept, book ------------------------------------------------
    def test_customer_quote_comes_from_the_selected_unconfirmed_quote(self):
        shipment, cheap, dear = self._quoted()
        with self.assertRaisesRegex(UserError, "Select a carrier rate"):
            shipment.action_freight_create_customer_quote()
        cheap.action_freight_select()
        self.assertEqual(shipment.freight_selected_quote_id, cheap)
        self.assertTrue(shipment.freight_fully_selected)
        self.assertFalse(shipment.freight_fully_booked)
        self.assertEqual((cheap.state, dear.state), ('draft', 'draft'), "nothing is confirmed, nothing is cancelled")
        shipment.action_freight_create_customer_quote()
        self.assertEqual(self._line_haul(shipment).price_unit, 1000.0)
        self.assertEqual(shipment.freight_stage, 'quoting', "no carrier is booked yet")
        # another quote can still be selected while the quotation is open: the price follows
        dear.action_freight_select()
        self.assertEqual(shipment.freight_selected_quote_id, dear)
        self.assertEqual(self._line_haul(shipment).price_unit, 1200.0)
        self.assertEqual((cheap.state, dear.state), ('draft', 'draft'))
        self.assertTrue(dear.freight_is_selected)
        self.assertFalse(cheap.freight_is_selected)
        # the customer accepts: the order is confirmed and the selected quote is booked, the other one cancelled
        shipment.action_freight_customer_accepted()
        self.assertEqual(shipment.freight_sale_id.state, 'sale')
        self.assertEqual((dear.state, cheap.state), ('purchase', 'cancel'))
        self.assertEqual((shipment.freight_stage, shipment.freight_carrier_id), ('booked', self.dear))
        with self.assertRaisesRegex(UserError, "cancelled"):
            cheap.action_freight_select()
        self.env['stock.picking'].freight_console_add_quote(shipment.id, self.cheap.id, 900)
        late = shipment.freight_quote_ids.filtered(lambda q: q.state == 'draft')
        with self.assertRaisesRegex(UserError, "already accepted"):
            late.action_freight_select()

    def test_the_selected_margin_goes_into_the_customer_price(self):
        shipment, cheap, _dear = self._quoted()
        cheap.freight_quote_margin = 150.0
        cheap.action_freight_select()
        shipment.action_freight_create_customer_quote()
        self.assertEqual(self._line_haul(shipment).price_unit, 1150.0)
        self.assertEqual(shipment._freight_booked_margin(), 150.0, "the old name still works")

    def test_booking_before_the_acceptance_is_refused_unless_a_manager_allows_it(self):
        shipment, cheap, dear = self._quoted()
        with self.assertRaisesRegex(UserError, "has not accepted"):
            cheap.action_freight_book()
        cheap.action_freight_select()
        shipment.action_freight_create_customer_quote()
        with self.assertRaisesRegex(UserError, "has not accepted"):
            cheap.action_freight_book()
        # only a Stock Manager allows it, with a reason that is not in the chatter
        with self.assertRaises(AccessError):
            shipment.with_user(self.clerk).action_freight_book_override()
        with self.assertRaises(AccessError):
            shipment.with_user(self.clerk).freight_book_override_apply("urgent")
        with self.assertRaises(UserError):
            shipment.with_user(self.manager).write({'freight_book_override': True})  # not around the wizard
        wizard = self.env['freight.book.override.wizard'].with_user(self.manager).create({
            'picking_id': shipment.id, 'reason': 'x'})
        with self.assertRaises(UserError):
            wizard.action_confirm()  # reason too short
        wizard.reason = "The carrier holds the slot only until tonight"
        wizard.action_confirm()
        self.assertTrue(shipment.freight_book_override)
        self.assertEqual(shipment.sudo().freight_book_override_by, self.manager)
        self.assertNotIn("tonight", " ".join(shipment.message_ids.mapped('body')))
        with self.assertRaises(AccessError):
            shipment.with_user(self.clerk).freight_book_override_reason
        cheap.action_freight_book()
        self.assertEqual((cheap.state, dear.state), ('purchase', 'cancel'))
        self.assertEqual(shipment.freight_stage, 'booked')
        self.assertEqual(shipment.freight_sale_id.state, 'draft', "the customer has still not accepted")
        # a dispatch is allowed too, with the permission
        shipment.write({'freight_stage': 'confirmed'})
        self.assertEqual(shipment.freight_stage, 'confirmed')

    def test_booking_follows_the_acceptance_automatically_and_a_failure_is_noted(self):
        shipment, cheap, dear = self._quoted()
        dear.action_freight_select()
        shipment.action_freight_create_customer_quote()
        dear.freight_quote_amount = 0.0  # the carrier's price is withdrawn after it was selected
        order = shipment.freight_sale_id
        order.action_confirm()
        self.assertEqual(order.state, 'sale', "the order stays confirmed")
        self.assertEqual(dear.state, 'draft')
        self.assertIn("could not be booked automatically", " ".join(shipment.message_ids.mapped('body')))
        self.assertFalse(shipment.freight_fully_booked)
        dear.freight_quote_amount = 1200.0
        dear.action_freight_book()  # by hand, now the customer accepted
        self.assertEqual((dear.state, shipment.freight_stage), ('purchase', 'booked'))

    def test_console_selects_before_acceptance_and_books_after(self):
        Picking = self.env['stock.picking']
        shipment, cheap, dear = self._quoted()
        Picking.freight_console_book_quote(dear.id)  # before the acceptance this only selects
        self.assertEqual((shipment.freight_selected_quote_id, dear.state), (dear, 'draft'))
        card = Picking.freight_console_read(shipment.id)
        self.assertTrue(card['fully_selected'])
        self.assertFalse(card['accepted'])
        self.assertEqual([q['selected'] for q in card['quotes'] if q['id'] == dear.id], [True])
        Picking.freight_console_select_quote(cheap.id)
        self.assertEqual(shipment.freight_selected_quote_id, cheap)
        shipment.action_freight_create_customer_quote()
        Picking.freight_console_confirm_order(shipment.id)
        self.assertEqual((cheap.state, shipment.freight_stage), ('purchase', 'booked'))

    # ---- A2: nothing is dispatched before the customer accepts -------------------------
    def _booked_by_override(self):
        shipment, cheap, _dear = self._quoted()
        allow_booking(shipment)
        cheap.action_freight_book()
        shipment.sudo().freight_book_override = False  # the permission is taken back: acceptance counts again
        return shipment

    def test_carrier_confirmed_and_picked_up_need_a_confirmed_customer_order(self):
        shipment = self._booked_by_override()
        self.assertEqual(shipment.freight_stage, 'booked')
        for attempt in (lambda: shipment.action_freight_carrier_confirmed(),
                        lambda: shipment.write({'freight_stage': 'confirmed'}),
                        lambda: self.env['stock.picking'].freight_console_set_stage(shipment.id, 'confirmed')):
            with self.assertRaisesRegex(UserError, "has not accepted"):
                attempt()
        self.assertEqual(shipment.freight_stage, 'booked')
        shipment.action_freight_create_customer_quote()
        with self.assertRaisesRegex(UserError, "has not accepted"):
            shipment.action_freight_carrier_confirmed()
        shipment.action_freight_customer_accepted()
        shipment.action_freight_carrier_confirmed()
        shipment.action_freight_picked_up()
        self.assertEqual(shipment.freight_stage, 'picked_up')

    def test_a_shipment_already_under_way_keeps_its_flow(self):
        shipment = self._booked_by_override()
        shipment.sudo().freight_legacy_flow = True
        shipment.action_freight_carrier_confirmed()
        self.assertEqual(shipment.freight_stage, 'confirmed')
        with self.assertRaises(UserError):
            shipment.with_user(self.manager).write({'freight_legacy_flow': False})  # the flag is not for users

    # ---- A3: the invoice never accepts the quotation ----------------------------------
    def test_invoicing_needs_a_confirmed_quotation_and_never_confirms_it(self):
        shipment = self._booked_by_override()
        shipment.freight_payment_option = 'now'
        self.assertFalse(shipment.freight_sale_id)
        self.assertFalse(shipment.freight_invoice_ready)
        with self.assertRaisesRegex(UserError, "has not accepted the quotation yet: confirm it first"):
            shipment.action_freight_create_invoice()
        self.assertFalse(shipment.freight_sale_id, "no quotation is made on the way")
        shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id
        with self.assertRaisesRegex(UserError, "confirm it first"):
            shipment.action_freight_create_invoice()
        self.assertEqual(order.state, 'draft', "the invoice did not accept the quotation")
        self.assertFalse(shipment.freight_invoice_ready)
        order.action_confirm()
        self.assertTrue(shipment.freight_invoice_ready)
        shipment.action_freight_create_invoice()
        self.assertEqual(shipment.freight_invoice_count, 1)

    # ---- B1: stages move forward, one step at a time, with a carrier ------------------
    def test_a_shipment_without_legs_cannot_jump_back_or_go_without_a_carrier(self):
        shipment = self._shipment([(self.furniture, 5)])
        with self.assertRaisesRegex(UserError, "cannot jump"):
            shipment.write({'freight_stage': 'delivered'})
        with self.assertRaisesRegex(UserError, "Book a carrier"):
            shipment.write({'freight_stage': 'booked'})
        with self.assertRaisesRegex(UserError, "cannot jump"):
            shipment.write({'freight_stage': 'picked_up'})
        self.assertEqual(shipment.freight_stage, 'draft')
        shipment.write({'freight_stage': 'quoting'})
        move_to_stage(shipment, 'picked_up')
        with self.assertRaisesRegex(UserError, "cannot go back"):
            shipment.write({'freight_stage': 'booked'})
        with self.assertRaisesRegex(UserError, "cannot go back"):
            shipment.write({'freight_stage': 'draft'})
        shipment.write({'freight_stage': 'in_transit'})
        with self.assertRaisesRegex(UserError, "cannot go back"):
            shipment.write({'freight_stage': 'confirmed'})
        shipment.write({'freight_stage': 'delivered'})  # out for delivery may be skipped
        self.assertEqual(shipment.state, 'done')

    def test_a_booked_quote_is_a_carrier_too(self):
        shipment = self._booked_by_override()
        shipment.sudo().freight_carrier_id = False
        shipment.sudo().freight_book_override = True
        shipment.write({'freight_stage': 'confirmed'})  # the booked quote counts as the carrier
        self.assertEqual(shipment.freight_stage, 'confirmed')

    def test_the_console_stage_method_enforces_the_same_rules(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.furniture, 5)])
        with self.assertRaisesRegex(UserError, "cannot jump"):
            Picking.freight_console_set_stage(shipment.id, 'delivered')
        with self.assertRaisesRegex(UserError, "Unknown stage"):
            Picking.freight_console_set_stage(shipment.id, 'teleported')
        with self.assertRaisesRegex(UserError, "Book a carrier"):
            Picking.freight_console_set_stage(shipment.id, 'booked')
        move_to_stage(shipment, 'confirmed')
        with self.assertRaisesRegex(UserError, "cannot go back"):
            Picking.freight_console_set_stage(shipment.id, 'booked')
        with self.assertRaisesRegex(UserError, "cannot jump"):
            Picking.freight_console_set_stage(shipment.id, 'in_transit')
        Picking.freight_console_set_stage(shipment.id, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'picked_up')

    def test_the_stage_check_cannot_be_skipped_with_a_client_context(self):
        shipment = self._shipment([(self.furniture, 5)])
        user_shipment = shipment.with_user(self.manager)
        for key in ('freight_skip_stage_check', 'install_mode'):
            with self.assertRaises(UserError):
                user_shipment.with_context(**{key: True}).write({'freight_stage': 'delivered'})
        with self.assertRaises(UserError):  # nor with the leg-sync key: the shipment has no legs
            user_shipment.with_context(freight_leg_sync=True).write({'freight_stage': 'delivered'})

    # ---- legs: acceptance applies to them too ------------------------------------------
    def test_a_leg_cannot_be_confirmed_before_the_customer_accepts(self):
        shipment = self._shipment([(self.furniture, 5)], mode='intermodal')
        leg = self.env['freight.leg'].create({'picking_id': shipment.id, 'mode': 'ftl', 'carrier_id': self.cheap.id})
        leg.write({'stage': 'booked'})
        with self.assertRaisesRegex(UserError, "has not accepted"):
            leg.write({'stage': 'confirmed'})
        allow_booking(shipment)
        leg.write({'stage': 'confirmed'})
        self.assertEqual(shipment.freight_stage, 'confirmed')

    def test_a_rate_per_leg_is_selected_and_booked_after_the_acceptance(self):
        shipment = self._shipment([(self.furniture, 5)], mode='intermodal')
        shipment.freight_payment_option = 'delivery'
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id},
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.depot.id}])
        Picking = self.env['stock.picking']
        Picking.freight_console_add_quote(shipment.id, self.cheap.id, 400, leg_id=legs[0].id)
        Picking.freight_console_add_quote(shipment.id, self.dear.id, 500, leg_id=legs[0].id)
        Picking.freight_console_add_quote(shipment.id, self.cheap.id, 700, leg_id=legs[1].id)
        first_cheap, first_dear = legs[0].quote_ids.sorted('id')
        second = legs[1].quote_ids
        first_cheap.action_freight_select()
        self.assertFalse(shipment.freight_fully_selected, "the second leg has no selected rate yet")
        with self.assertRaisesRegex(UserError, "every leg"):
            shipment.action_freight_create_customer_quote()
        second.action_freight_select()
        self.assertTrue(shipment.freight_fully_selected)
        self.assertEqual((first_cheap.state, first_dear.state, second.state), ('draft', 'draft', 'draft'))
        shipment.action_freight_create_customer_quote()
        self.assertEqual(self._line_haul(shipment).price_unit, 1100.0, "the selected cost of both legs")
        shipment.action_freight_customer_accepted()
        self.assertEqual((first_cheap.state, first_dear.state, second.state), ('purchase', 'cancel', 'purchase'))
        self.assertTrue(shipment.freight_fully_booked)

    # ---- C6: the warehouse options (pickup / delivery modes) belong to the warehouse module -----------------------------------
    def test_warehouse_modes_are_refused_without_the_warehouse_module(self):
        shipment = self._shipment([(self.furniture, 5)])
        original = Environment.__contains__

        def contains(env, name):
            return False if name == 'freight.warehouse.zone' else original(env, name)

        with patch.object(Environment, '__contains__', contains):
            with self.assertRaises(ValidationError):
                shipment.freight_pickup_mode = 'dropoff'
            with self.assertRaises(ValidationError):
                shipment.freight_delivery_mode = 'collect'
        if 'freight.warehouse.zone' in self.env:  # the module is installed again
            shipment.freight_pickup_mode = 'dropoff'


    # ---- the person to ask for at the pickup and delivery addresses
    def test_console_saves_and_reads_the_contact_name_and_phone_of_both_addresses(self):
        shipment = self._shipment([(self.furniture, 5)])
        Picking = self.env['stock.picking']
        Picking.freight_console_save(shipment.id, {
            'pickup_contact': ' Ravi Kumar ', 'pickup_phone': '+91 98470 11111',
            'delivery_contact': 'Anna Schmidt', 'delivery_phone': '+49 30 1234'})
        self.assertEqual(shipment.freight_pickup_contact, 'Ravi Kumar')
        self.assertEqual(shipment.freight_delivery_phone, '+49 30 1234')
        data = Picking.freight_console_read(shipment.id)
        self.assertEqual((data['pickup_contact'], data['pickup_phone']), ('Ravi Kumar', '+91 98470 11111'))
        self.assertEqual((data['delivery_contact'], data['delivery_phone']), ('Anna Schmidt', '+49 30 1234'))
        Picking.freight_console_save(shipment.id, {'pickup_contact': ''})
        self.assertFalse(shipment.freight_pickup_contact)

    def test_the_direction_follows_the_countries_and_can_be_set_by_hand(self):
        shipment = self._shipment([(self.furniture, 5)])
        field = shipment._fields['freight_direction']
        self.assertEqual([tuple(x) for x in field.selection], [('export', "Export"), ('import', "Import")])
        self.assertTrue(field.store and field.compute)
        self.assertFalse(field.readonly)
        self.assertFalse(field.copy)
        self.assertTrue(field.tracking)
        home = shipment.company_id.country_id
        abroad = self.env['res.country'].search([('id', '!=', home.id)], limit=1)
        shipment.pickup_partner_id.country_id = home
        shipment.partner_id.country_id = abroad
        self.assertEqual(shipment.freight_direction, 'export')
        shipment.pickup_partner_id.country_id = abroad
        shipment.partner_id.country_id = home
        self.assertEqual(shipment.freight_direction, 'import')
        shipment.pickup_partner_id.country_id = home
        self.assertFalse(shipment.freight_direction, "inside one country: no direction")
        shipment.freight_direction = 'export'  # readonly=False: a user can set it
        self.assertEqual(shipment.freight_direction, 'export')

    def test_the_direction_goes_from_the_inquiry_to_the_shipment_and_back(self):
        Picking = self.env['stock.picking']
        partner = self.env['res.partner'].create({'name': 'Inquiry Customer', 'email': 'inq@example.com'})
        lead_id = Picking.freight_console_create_lead({
            'partner_id': partner.id, 'mode': 'ocean', 'direction': 'import',
            'origin': 'Hamburg', 'destination': 'Kochi'})
        lead = self.env['crm.lead'].browse(lead_id)
        self.assertEqual(lead.freight_direction, 'import')
        self.assertEqual(Picking.freight_console_leads()[0]['direction'], 'import')
        lead.action_freight_convert_to_shipment()
        shipment = lead.freight_shipment_ids
        self.assertEqual(shipment.freight_direction, 'import', "the inquiry's choice is kept, not recomputed")
        shipment.freight_direction = 'export'
        self.assertEqual(lead.freight_direction, 'export', "a change on the shipment goes back to the inquiry")
        self.assertEqual(Picking.freight_console_read(shipment.id)['direction'], 'export')
        Picking.freight_console_save(shipment.id, {'direction': ''})
        self.assertFalse(shipment.freight_direction)
