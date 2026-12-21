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
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestRouteLock(FreightDgCase):
    """The route (pickup, delivery, mode, legs) locks like the cargo; a sales manager approves one edit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.salesman = new_test_user(cls.env, 'rl_sales', groups='base.group_user,sales_team.group_sale_salesman')
        cls.manager = new_test_user(
            cls.env, 'rl_manager', groups='base.group_user,sales_team.group_sale_manager,stock.group_stock_user')
        cls.site = cls.env['res.partner'].create({'name': 'RL Other Site', 'city': 'Elsewhere'})

    def _locked(self):
        shipment = self._shipment([(self.furniture, 50)])
        shipment.user_id = self.salesman
        shipment.action_freight_lock_route()
        return shipment

    def _ask(self, shipment):
        wizard = self.env['freight.cargo.unlock.wizard'].with_user(self.salesman).create({
            'picking_id': shipment.id, 'scope': 'route', 'reason': 'customer_revised', 'note': "New delivery site"})
        wizard.action_request()
        return shipment.freight_route_pending_id

    def test_a_locked_route_refuses_changes(self):
        shipment = self._shipment([(self.furniture, 50)])
        shipment.write({'partner_id': self.site.id})  # open: free to change
        shipment.action_freight_lock_route()
        self.assertTrue(shipment.freight_route_locked)
        self.assertFalse(shipment.freight_cargo_locked, "the cargo has its own lock")
        with self.assertRaises(UserError):
            shipment.write({'partner_id': self.depot.id})
        with self.assertRaises(UserError):
            shipment.write({'freight_mode': 'air'})
        shipment.write({'partner_id': self.site.id})  # an unchanged value is not a change
        shipment.note = "A note"

    def test_a_leg_can_be_added_while_the_route_is_locked(self):
        shipment = self._shipment([(self.furniture, 50)])
        shipment.freight_mode = 'intermodal'
        shipment.action_freight_lock_route()
        leg = self.env['freight.leg'].create({'picking_id': shipment.id, 'mode': 'ftl', 'origin_place': 'A', 'dest_place': 'B'})
        self.assertIn(leg, shipment.freight_leg_ids)
        self.assertTrue(shipment.freight_route_locked, "adding a leg does not unlock the route")
        with self.assertRaises(UserError):
            leg.write({'dest_place': 'C'})  # changing it still needs an approved unlock
        with self.assertRaises(UserError):
            leg.unlink()

    def test_the_console_cannot_change_a_locked_route(self):
        shipment = self._locked()
        self.env['stock.picking'].freight_console_save(shipment.id, {'delivery_id': self.site.id})
        self.assertNotEqual(shipment.partner_id, self.site, "the locked route ignores the save")

    def test_request_approve_edit_and_lock_again(self):
        shipment = self._locked()
        request = self._ask(shipment)
        self.assertEqual(request.scope, 'route')
        self.assertFalse(shipment.freight_cargo_pending_id, "a route request is not a cargo request")
        with self.assertRaises(AccessError):
            request.with_user(self.salesman).action_approve()
        request.with_user(self.manager).action_approve()
        self.assertFalse(shipment.freight_route_locked)
        self.assertTrue(shipment.freight_route_open_id)
        shipment.write({'partner_id': self.site.id})
        shipment.action_freight_lock_route()
        self.assertTrue(shipment.freight_route_locked)
        self.assertEqual(request.state, 'approved')
        self.assertTrue(request.relock_date)
        with self.assertRaises(UserError):
            shipment.write({'partner_id': self.depot.id})

    def test_reject_needs_a_comment_and_keeps_the_lock(self):
        shipment = self._locked()
        request = self._ask(shipment)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_reject("  ")
        request.with_user(self.manager).action_reject("Not now")
        self.assertTrue(shipment.freight_route_locked)
        self.assertEqual(request.state, 'rejected')

    def test_an_unused_unlock_expires(self):
        shipment = self._locked()
        request = self._ask(shipment)
        request.with_user(self.manager).action_approve()
        request.decision_date = request.decision_date.replace(year=2000)
        self.env['freight.cargo.unlock.request']._cron_expire_unlocks()
        self.assertTrue(shipment.freight_route_locked)
        self.assertEqual(request.state, 'expired')

    def test_the_customer_quotation_locks_the_route(self):
        shipment = self._shipment([(self.furniture, 50)])
        hauler = self._carrier('RL Hauler')
        self.env['stock.picking'].freight_console_add_quote(shipment.id, hauler.id, 1000)
        shipment.freight_quote_ids.filtered(lambda q: q.partner_id == hauler).action_freight_select()
        shipment.action_freight_create_customer_quote()
        self.assertTrue(shipment.freight_route_locked)
        self.assertTrue(shipment.freight_cargo_locked)
