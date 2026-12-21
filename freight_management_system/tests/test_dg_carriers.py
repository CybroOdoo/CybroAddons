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

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgCarriers(FreightDgCase):
    """Carriers for dangerous goods: approval, classes, modes, licence; and what the RFQ tells them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rule = cls.env['freight.dg.segregation.rule']
        c3, c5, c8 = (cls.env.ref(f'freight_management_system.dg_class_{n}') for n in (3, 5, 8))
        cls.normal_hauler = cls._carrier('Normal Hauler')
        cls.dg_hauler = cls._carrier(
            'DG Hauler', dg_approved=True, dg_license_number='DG-1', dg_approved_class_ids=[Command.set((c3 | c5).ids)],
            dg_license_expiry=fields.Date.add(cls.today, days=200))
        cls.any_class_hauler = cls._carrier(
            'Any Class DG Hauler', dg_approved=True, dg_license_expiry=fields.Date.add(cls.today, days=200))
        cls.acid_hauler = cls._carrier(
            'Acid Hauler', dg_approved=True, dg_approved_class_ids=[Command.set(c8.ids)],
            dg_license_expiry=fields.Date.add(cls.today, days=200))
        cls.expired_hauler = cls._carrier(
            'Expired Licence Hauler', dg_approved=True, dg_license_expiry=fields.Date.add(cls.today, days=-3))
        cls.road_only_hauler = cls._carrier(
            'Road Only DG Hauler', dg_approved=True, dg_license_expiry=fields.Date.add(cls.today, days=200),
            dg_approved_transport_mode_ids=[Command.set(cls.mode['ftl'].ids)])

    def _by_name(self, shipment, leg=None):
        return {c['carrier'].name: c for c in shipment._freight_carrier_candidates(leg)}

    # ------------------------------------------------------------------
    # Test 1: normal cargo needs no DG approval
    # ------------------------------------------------------------------
    def test_normal_cargo_uses_every_normal_carrier(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200)])
        got = self._by_name(shipment)
        self.assertTrue(all(c['eligible'] for c in got.values() if c['carrier'] != self.expired_hauler
                            or True), "no DG rule applies to normal cargo")
        self.assertTrue(got['Normal Hauler']['eligible'])
        self.assertTrue(got['Expired Licence Hauler']['eligible'], "a DG licence does not matter for normal cargo")
        orders = shipment._freight_request_quotes()
        self.assertIn(self.normal_hauler, orders.partner_id)
        self.assertFalse(orders.order_line.filtered(lambda line: line.display_type == 'line_note'), "no DG note")

    # ------------------------------------------------------------------
    # Test 2: dangerous goods only
    # ------------------------------------------------------------------
    def test_dangerous_goods_only_suggests_approved_carriers(self):
        shipment = self._shipment([(self.paint, 500), (self.solvent, 300)])
        got = self._by_name(shipment)
        self.assertFalse(got['Normal Hauler']['eligible'])
        self.assertIn("Not approved for dangerous goods", got['Normal Hauler']['reasons'])
        for name in ('DG Hauler', 'Any Class DG Hauler'):
            self.assertTrue(got[name]['eligible'], name)
        orders = shipment._freight_request_quotes()
        self.assertEqual(set(orders.partner_id.mapped('name')),
                         {'DG Hauler', 'Any Class DG Hauler', 'Road Only DG Hauler'},
                         "the default request asks only the approved, eligible carriers")

    # ------------------------------------------------------------------
    # Test 3: mixed cargo
    # ------------------------------------------------------------------
    def test_mixed_cargo_considers_the_dangerous_part(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200), (self.paint, 300)])
        got = self._by_name(shipment)
        self.assertFalse(got['Normal Hauler']['eligible'], "it cannot take the paint")
        self.assertTrue(got['DG Hauler']['eligible'])
        self.assertFalse(got['Acid Hauler']['eligible'], "approved for class 8 only")
        self.assertIn("class 3", " ".join(got['Acid Hauler']['reasons']))

    def test_mixed_cargo_needs_every_dangerous_class(self):
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300), (self.oxidizer, 100)])
        c3 = self.env.ref('freight_management_system.dg_class_3')
        self.dg_hauler.dg_approved_class_ids = c3
        got = self._by_name(shipment)
        self.assertFalse(got['DG Hauler']['eligible'])
        self.assertIn("class 5", " ".join(got['DG Hauler']['reasons']), "5.1 is class 5")
        self.assertTrue(got['Any Class DG Hauler']['eligible'], "no class list: every class")

    def test_class_codes_cover_their_divisions(self):
        c5 = self.env.ref('freight_management_system.dg_class_5')
        self.dg_hauler.dg_approved_class_ids |= c5
        shipment = self._shipment([(self.oxidizer, 100)])
        self.assertTrue(self._by_name(shipment)['DG Hauler']['eligible'])

    # ------------------------------------------------------------------
    # Test 5: expired licence
    # ------------------------------------------------------------------
    def test_expired_dg_licence_is_excluded_with_its_reason(self):
        shipment = self._shipment([(self.paint, 500)])
        item = self._by_name(shipment)['Expired Licence Hauler']
        self.assertFalse(item['eligible'])
        self.assertTrue(item['locked'] and item['dg_locked'])
        self.assertIn("DG licence expired on", " ".join(item['reasons']))
        orders = shipment._freight_request_quotes()
        self.assertNotIn(self.expired_hauler, orders.partner_id, "not in the default suggestions")

    def test_backend_refuses_an_unapproved_carrier_without_an_override(self):
        shipment = self._shipment([(self.paint, 500)])
        for carrier in (self.expired_hauler, self.normal_hauler):
            with self.assertRaises(UserError):
                shipment._freight_request_quotes(carriers=carrier)

    def test_only_a_dg_manager_overrides_the_dg_approval(self):
        shipment = self._shipment([(self.paint, 500)])
        stock_manager = new_test_user(self.env, 'dg_stockboss', groups='stock.group_stock_manager,purchase.group_purchase_user')
        with self.assertRaises(AccessError):
            shipment.with_user(stock_manager)._freight_request_quotes(
                carriers=self.expired_hauler, overrides=self.expired_hauler)
        manager = new_test_user(self.env, 'dg_chief2', groups='freight_management_system.group_freight_dg_manager,purchase.group_purchase_user')
        orders = shipment.with_user(manager)._freight_request_quotes(
            carriers=self.expired_hauler, overrides=self.expired_hauler)
        self.assertEqual(orders.partner_id, self.expired_hauler)
        self.assertIn("Override", shipment.message_ids[0].body)

    def test_dg_approval_needs_the_licence_on_file(self):
        """A carrier cannot be approved for dangerous goods, or stay approved, without its licence."""
        with self.assertRaises(ValidationError):
            self.dg_hauler.dg_license_expiry = False
        with self.assertRaises(ValidationError):
            self.dg_hauler.dg_license_file = False
        with self.assertRaises(ValidationError):
            self.normal_hauler.dg_approved = True

    def test_dg_transport_modes(self):
        item = self._by_name(self._shipment([(self.paint, 500)], mode='ocean'))['Road Only DG Hauler']
        self.assertFalse(item['eligible'])
        self.assertIn("by Ocean", " ".join(item['reasons']))
        self.assertTrue(self._by_name(self._shipment([(self.paint, 500)], mode='ftl'))['Road Only DG Hauler']['eligible'])

    def test_existing_selection_rules_still_apply_to_dg_carriers(self):
        self.dg_hauler.freight_mode_ids = self.mode['air']
        item = self._by_name(self._shipment([(self.paint, 500)], mode='ocean'))['DG Hauler']
        self.assertFalse(item['eligible'])
        self.assertIn("Does not serve", " ".join(item['reasons']))

    def test_duplicate_requests_are_still_prevented(self):
        shipment = self._shipment([(self.paint, 500)])
        shipment._freight_request_quotes(carriers=self.dg_hauler)
        self.assertFalse(shipment._freight_request_quotes(carriers=self.dg_hauler))

    def test_dg_approval_is_managed_by_dg_managers_only(self):
        user = new_test_user(self.env, 'dg_partner_user', groups='stock.group_stock_manager')
        with self.assertRaises(AccessError):
            self.normal_hauler.with_user(user).write({'dg_approved': True})
        manager = new_test_user(self.env, 'dg_partner_mgr', groups='freight_management_system.group_freight_dg_manager,base.group_partner_manager')
        self.normal_hauler.with_user(manager).write({
            'dg_approved': True, 'dg_license_number': 'DG-77', 'dg_license_expiry': fields.Date.add(self.today, days=90),
            'dg_license_file': base64.b64encode(b'licence').decode(), 'dg_license_filename': 'licence.pdf'})
        self.assertEqual(self.normal_hauler.dg_license_number, 'DG-77')

    def test_licence_status(self):
        self.assertEqual(self.dg_hauler.dg_license_status, 'valid')
        self.assertEqual(self.expired_hauler.dg_license_status, 'expired')
        self.assertEqual(self.normal_hauler.dg_license_status, 'none')  # not approved: no licence needed

    # ------------------------------------------------------------------
    # the wizard and the console
    # ------------------------------------------------------------------
    def test_wizard_marks_dg_locked_lines_and_who_may_override(self):
        shipment = self._shipment([(self.paint, 500)])
        Wizard = self.env['freight.quote.request.wizard'].with_context(default_picking_id=shipment.id)
        wizard = Wizard.create(Wizard.default_get(list(Wizard._fields)))
        line = wizard.line_ids.filtered(lambda rec: rec.carrier_id == self.normal_hauler)
        self.assertTrue(line.dg_locked and line.locked)
        self.assertEqual(line.status, 'excluded')
        self.assertFalse(line.selected)
        stock_manager = new_test_user(self.env, 'dg_wiz_stock', groups='stock.group_stock_manager')
        self.assertFalse(line.with_user(stock_manager).can_override)
        manager = new_test_user(self.env, 'dg_wiz_dg', groups='stock.group_stock_user,freight_management_system.group_freight_dg_manager')
        self.assertTrue(line.with_user(manager).can_override)
        eligible = wizard.line_ids.filtered(lambda line: line.carrier_id == self.dg_hauler)
        self.assertTrue(eligible.selected)

    def test_console_options_show_dg_exclusions(self):
        shipment = self._shipment([(self.paint, 500)])
        data = self.env['stock.picking'].freight_console_carrier_options(shipment.id)
        carriers = {c['name']: c for c in data['sections'][0]['carriers']}
        self.assertTrue(carriers['Normal Hauler']['dg_locked'])
        self.assertIn("Not approved for dangerous goods", carriers['Normal Hauler']['reasons'])
        self.assertTrue(carriers['DG Hauler']['selected'])
        self.assertFalse(carriers['Normal Hauler']['selected'])
        with self.assertRaises(UserError):
            self.env['stock.picking'].freight_console_send_requests(
                shipment.id, [{'leg_id': False, 'carrier_ids': [self.normal_hauler.id], 'override_ids': []}])

    # ------------------------------------------------------------------
    # what the RFQ tells the carrier
    # ------------------------------------------------------------------
    def _notes(self, order):
        return order.order_line.filtered(lambda line: line.display_type == 'line_note').sorted('sequence').mapped('name')

    def test_rfq_for_dangerous_goods_lists_every_line(self):
        shipment = self._shipment([(self.paint, 500), (self.solvent, 300)])
        order = shipment._freight_request_quotes(carriers=self.dg_hauler)
        notes = self._notes(order)
        self.assertIn("Cargo type: Dangerous goods", notes[0])
        self.assertTrue(any("UN1263 Paint · class 3 · packing group II · flash point 12.0 °C · 500 kg" in n
                            for n in notes), notes)
        self.assertTrue(any("UN1993" in n and "300 kg" in n for n in notes))
        kinds = order.order_line.sorted('sequence').mapped('display_type')
        self.assertEqual(kinds[-1], False, "the line haul stays last")

    def test_rfq_for_mixed_cargo_separates_normal_and_dangerous(self):
        shipment = self._shipment([(self.furniture, 500), (self.clothes, 200), (self.paint, 300)])
        order = shipment._freight_request_quotes(carriers=self.dg_hauler)
        notes = self._notes(order)
        self.assertIn("Cargo type: Mixed cargo", notes[0])
        normal = [n for n in notes if n.startswith("Normal cargo:")]
        self.assertEqual(len(normal), 1)
        self.assertIn("DG Test Furniture 500 kg", normal[0])
        self.assertIn("DG Test Clothes 200 kg", normal[0])
        self.assertEqual(len([n for n in notes if n.startswith("Dangerous goods: UN")]), 1)
        self.assertNotIn("UN1263", normal[0], "dangerous goods are not listed as normal cargo")

    def test_rfq_price_and_booking_still_work_with_the_notes(self):
        shipment = self._shipment([(self.paint, 500)])
        order = shipment._freight_request_quotes(carriers=self.dg_hauler)
        order.freight_quote_amount = 1200.0
        self.assertEqual(order.amount_untaxed, 1200.0)

    def test_the_quote_request_email_lists_the_dangerous_goods(self):
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300)])
        order = shipment._freight_request_quotes(carriers=self.dg_hauler)
        template = self.env.ref('freight_management_system.mail_template_freight_quote_request')
        body = template._render_field('body_html', order.ids)[order.id]
        self.assertIn("Mixed cargo", body)
        self.assertIn("UN1263 Paint", body)
        self.assertIn("DG Test Furniture 500 kg", body)
        normal_order = self._shipment([(self.furniture, 500)])._freight_request_quotes(carriers=self.normal_hauler)
        self.assertNotIn("Dangerous goods", template._render_field('body_html', normal_order.ids)[normal_order.id])
