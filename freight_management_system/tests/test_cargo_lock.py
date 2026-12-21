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
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase, book_quote


@tagged('post_install', '-at_install')
class TestCargoLock(FreightDgCase):
    """Saving the cargo locks it; a sales manager approves a change, which covers one edit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.salesman = new_test_user(env, 'cl_sales', groups='base.group_user,sales_team.group_sale_salesman')
        cls.manager = new_test_user(env, 'cl_manager', groups='base.group_user,sales_team.group_sale_manager,stock.group_stock_user')

    def _locked_shipment(self):
        shipment = self._shipment([(self.furniture, 50)])
        shipment.user_id = self.salesman
        self._save(shipment, lock=True)
        return shipment

    def _save(self, shipment, weight=None, lock=True, user=None):
        move = shipment.move_ids[:1]
        line = {'id': move.id, 'product_id': move.product_id.id, 'qty': move.product_uom_qty,
                'weight': weight or move.freight_weight, 'volume': move.freight_volume, 'measured': bool(weight)}
        return self.env['stock.picking'].with_user(user or self.env.user).freight_console_save(
            shipment.id, {'cargo': [line], 'lock_cargo': lock})

    def _ask(self, shipment, user=None, note="The customer sent new weights"):
        wizard = self.env['freight.cargo.unlock.wizard'].with_user(user or self.salesman).create({
            'picking_id': shipment.id, 'reason': 'customer_revised', 'note': note})
        wizard.action_request()
        return shipment.freight_cargo_pending_id

    def _book(self, shipment):
        carrier = self._carrier('CL Carrier')
        self.env['stock.picking'].freight_console_add_quote(shipment.id, carrier.id, 1000)
        book_quote(shipment.freight_quote_ids.filtered(lambda q: q.partner_id == carrier))

    # ---- the lock
    def test_saving_locks_the_cargo_on_every_route(self):
        shipment = self._shipment([(self.furniture, 50)])
        self.assertFalse(shipment.freight_cargo_locked)
        self._save(shipment, lock=False)
        self.assertFalse(shipment.freight_cargo_locked, "a draft save stays open")
        self._save(shipment, lock=True)
        self.assertTrue(shipment.freight_cargo_locked)
        self.assertTrue(shipment.freight_cargo_locked_by)
        self.assertTrue(shipment.freight_cargo_locked_date)
        move = shipment.move_ids[:1]
        with self.assertRaises(UserError):
            self._save(shipment, weight=999)  # the console
        with self.assertRaises(UserError):
            move.write({'freight_weight': 999.0})  # a direct write
        with self.assertRaises(UserError):
            move.write({'product_uom_qty': move.product_uom_qty + 3})
        with self.assertRaises(UserError):
            shipment.write({'move_ids': [(1, move.id, {'freight_volume': 77.0})]})  # the form view
        with self.assertRaises(UserError):
            move.unlink()
        with self.assertRaises(UserError):
            self.env['stock.move'].create({
                'picking_id': shipment.id, 'product_id': move.product_id.id, 'uom_id': move.uom_id.id,
                'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
                'product_uom_qty': 1.0})
        # notes and documents stay editable, and an unchanged value is not a change
        move.description_picking = "Marks: fragile"
        move.write({'product_uom_qty': move.product_uom_qty})
        shipment.note = "A note"

    # ---- asking and deciding
    def test_only_a_sales_manager_approves_or_rejects(self):
        shipment = self._locked_shipment()
        request = self._ask(shipment)
        self.assertEqual(request.state, 'pending')
        with self.assertRaises(AccessError):
            request.with_user(self.salesman).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(self.salesman).action_reject("no")
        self.assertTrue(shipment.freight_cargo_locked)

    def test_only_one_pending_request_per_shipment(self):
        shipment = self._locked_shipment()
        self._ask(shipment)
        with self.assertRaises(UserError):
            self._ask(shipment)
        with self.assertRaises(ValidationError):
            self.env['freight.cargo.unlock.request'].create({
                'picking_id': shipment.id, 'reason': 'other', 'note': 'second'})

    def test_request_notifies_the_managers_with_an_activity(self):
        shipment = self._locked_shipment()
        request = self._ask(shipment)
        activities = request.activity_ids
        self.assertIn(self.manager, activities.user_id)
        request.with_user(self.manager).action_approve()
        self.assertFalse(request.activity_ids, "the activity is done once decided")

    def test_approve_edit_save_locks_again_and_logs_the_change(self):
        shipment = self._locked_shipment()
        request = self._ask(shipment)
        request.with_user(self.manager).action_approve()
        self.assertEqual(request.state, 'approved')
        self.assertFalse(shipment.freight_cargo_locked)
        self._save(shipment, weight=1450.0, lock=True, user=self.salesman)
        self.assertTrue(shipment.freight_cargo_locked, "the next save locks it again")
        self.assertTrue(request.relock_date)
        log = shipment.message_ids.filtered(lambda m: 'locked again' in (m.body or ''))
        self.assertTrue(log)
        body = log[0].body
        self.assertIn('Weight', body)
        self.assertIn('→', body)
        self.assertIn('1,450', body)
        self.assertIn('customer', body.lower())  # the reason
        self.assertIn(self.manager.name, body)
        self.assertIn(self.salesman.name, body)
        with self.assertRaises(UserError):
            self._save(shipment, weight=1.0)

    def test_reject_keeps_it_locked_and_tells_the_requester(self):
        shipment = self._locked_shipment()
        request = self._ask(shipment)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_reject("  ")
        request.with_user(self.manager).action_reject("Send the revised order first")
        self.assertEqual(request.state, 'rejected')
        self.assertTrue(shipment.freight_cargo_locked)
        message = shipment.message_ids.filtered(lambda m: 'rejected' in (m.body or ''))[:1]
        self.assertIn(self.salesman.partner_id, message.partner_ids)

    def test_a_manager_can_unlock_directly_and_it_is_logged(self):
        shipment = self._locked_shipment()
        wizard = self.env['freight.cargo.unlock.wizard'].with_user(self.manager).create({
            'picking_id': shipment.id, 'reason': 'data_error', 'note': 'Wrong unit'})
        wizard.action_unlock_now()
        request = shipment.freight_cargo_open_id
        self.assertTrue(request.direct)
        self.assertEqual(request.state, 'approved')
        self.assertFalse(shipment.freight_cargo_locked)
        with self.assertRaises(AccessError):
            self.env['freight.cargo.unlock.wizard'].with_user(self.salesman).create({
                'picking_id': shipment.id, 'reason': 'other', 'note': 'x'}).action_unlock_now()

    def test_an_unused_unlock_expires_after_30_minutes(self):
        shipment = self._locked_shipment()
        request = self._ask(shipment)
        request.with_user(self.manager).action_approve()
        self.env['freight.cargo.unlock.request']._cron_expire_unlocks()
        self.assertFalse(shipment.freight_cargo_locked, "still within the 30 minutes")
        request.decision_date = fields.Datetime.now() - timedelta(minutes=31)
        self.env['freight.cargo.unlock.request']._cron_expire_unlocks()
        self.assertTrue(shipment.freight_cargo_locked)
        self.assertEqual(request.state, 'expired')
        self.assertTrue(shipment.message_ids.filtered(lambda m: 'locked again' in (m.body or '')))

    def test_a_change_after_quotes_shows_the_warning(self):
        shipment = self._locked_shipment()
        carrier = self._carrier('CL Quote Carrier')
        self.env['stock.picking'].freight_console_add_quote(shipment.id, carrier.id, 900)
        request = self._ask(shipment)
        request.with_user(self.manager).action_approve()
        self._save(shipment, weight=777.0, lock=True)
        self.assertTrue(shipment.freight_cargo_changed)
        self.assertTrue(shipment._console_cargo_lock()['changed'])

    # ---- the hard stop
    def test_a_booking_blocks_the_unlock(self):
        shipment = self._locked_shipment()
        pending = self._ask(shipment)
        self._book(shipment)
        self.assertTrue(shipment.freight_cargo_hard_stop)
        with self.assertRaisesRegex(UserError, "Cancel the confirmed order/booking"):
            pending.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            self.env['freight.cargo.unlock.wizard'].with_user(self.salesman).create({
                'picking_id': shipment.id, 'reason': 'other', 'note': 'again'}).action_request()

    def test_a_confirmed_order_blocks_the_unlock(self):
        shipment = self._locked_shipment()
        shipment.freight_payment_option = 'delivery'
        self._book(shipment)
        shipment.action_freight_create_customer_quote()
        shipment.freight_sale_id.action_confirm()
        self.assertTrue(shipment.freight_cargo_hard_stop)
        self.assertFalse(shipment._console_cargo_lock()['can_request'])
        with self.assertRaisesRegex(UserError, "Cancel the confirmed order/booking"):
            self._ask(shipment)
