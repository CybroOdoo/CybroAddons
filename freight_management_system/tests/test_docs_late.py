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
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import FreightDgCase, book_quote


@tagged('post_install', '-at_install')
class TestLateCustomerDocuments(FreightDgCase):
    """The overdue flag, the reminders and the re-planned dates."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer.email = 'customer@example.com'
        cls.carrier = cls._carrier('Late Docs Carrier', modes=('ftl', 'ocean', 'air'))

    def _export(self, mode='ocean'):
        """An export shipment: the customer owes the commercial invoice and the packing list."""
        shipment = self._shipment([(self.furniture, 5)], mode=mode)
        shipment.pickup_partner_id.country_id = self.env.ref('base.in')
        shipment.partner_id.country_id = self.env.ref('base.de')
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required'])
        self.assertTrue(shipment._freight_outstanding_customer_docs())
        return shipment

    def _mails(self, shipment, subject):
        return self.env['mail.mail'].search([('model', '=', 'stock.picking'), ('res_id', '=', shipment.id),
                                             ('subject', 'ilike', subject)])

    def _days(self, days):
        return fields.Date.context_today(self.env['stock.picking']) + timedelta(days=days)

    # ------------------------------------------------------------------
    def test_overdue_flag_filter_and_one_activity(self):
        shipment = self._export()
        self.assertFalse(shipment.freight_docs_overdue, "no due date yet")
        shipment.freight_docs_due_date = self._days(1)
        self.assertFalse(shipment.freight_docs_overdue, "not due yet")
        shipment.freight_docs_due_date = self._days(-1)
        self.assertTrue(shipment.freight_docs_overdue)
        # a confirmed order is the case that matters most
        shipment.freight_sale_id = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': self.furniture.product_id.id, 'product_uom_qty': 1,
                                           'price_unit': 50.0})]})
        shipment.freight_sale_id.action_confirm()
        found = self.env['stock.picking'].search([('freight_docs_overdue', '=', True), ('id', '=', shipment.id)])
        self.assertEqual(found, shipment, "late documents of a confirmed order are listed")

        Picking = self.env['stock.picking']
        Picking._cron_freight_docs_follow_up()
        Picking._cron_freight_docs_follow_up()
        activities = self.env['mail.activity'].search([('res_model', '=', 'stock.picking'), ('res_id', '=', shipment.id)])
        self.assertEqual(len(activities), 1, "the salesperson is told once")
        self.assertEqual(activities.user_id, shipment.user_id)

        # nothing outstanding any more: the flag clears
        with patch.object(type(shipment), '_freight_outstanding_customer_docs', return_value=[]):
            shipment._freight_docs_refresh_overdue()
        self.assertFalse(shipment.freight_docs_overdue)

    def test_cancelled_and_delivered_are_not_late(self):
        shipment = self._export()
        shipment.freight_docs_due_date = self._days(-1)
        self.assertTrue(shipment.freight_docs_overdue)
        shipment.action_cancel()
        self.env['stock.picking']._cron_freight_docs_follow_up()
        self.assertFalse(shipment.freight_docs_overdue)

    # ------------------------------------------------------------------
    def test_reminders_are_sent_once_each(self):
        Picking = self.env['stock.picking']
        shipment = self._export()
        shipment.freight_docs_due_date = self._days(3)
        Picking._cron_freight_docs_follow_up()
        self.assertFalse(self._mails(shipment, 'documents'), "too early: nothing yet")

        shipment.freight_docs_due_date = self._days(2)
        Picking._cron_freight_docs_follow_up()
        Picking._cron_freight_docs_follow_up()
        self.assertEqual(len(self._mails(shipment, 'due soon')), 1, "2 days before: once")

        shipment.freight_docs_due_date = self._days(0)  # a new due date starts the reminders again
        Picking._cron_freight_docs_follow_up()
        Picking._cron_freight_docs_follow_up()
        self.assertEqual(len(self._mails(shipment, 'due today')), 1, "on the due date: once")
        self.assertIn('Upload your documents', self._mails(shipment, 'due today').body_html)
        self.assertIn('Commercial Invoice', self._mails(shipment, 'due today').body_html)

        shipment.freight_docs_due_date = self._days(-1)
        Picking._cron_freight_docs_follow_up()
        Picking._cron_freight_docs_follow_up()
        self.assertEqual(len(self._mails(shipment, 'are late')), 1, "one overdue e-mail")
        shipment.freight_docs_reminders_sent = 'overdue'
        shipment.freight_docs_due_date = self._days(-1)
        shipment.freight_docs_reminders_sent = 'overdue'
        for _day in range(3):  # later days: nothing more
            Picking._cron_freight_docs_follow_up()
        self.assertEqual(len(self._mails(shipment, 'are late')), 1)

    def test_no_reminder_when_nothing_is_outstanding_or_closed(self):
        Picking = self.env['stock.picking']
        shipment = self._export()
        shipment.freight_docs_due_date = self._days(0)
        with patch.object(type(shipment), '_freight_outstanding_customer_docs', return_value=[]):
            Picking._cron_freight_docs_follow_up()
        self.assertFalse(self._mails(shipment, 'due today'))
        shipment.action_cancel()
        Picking._cron_freight_docs_follow_up()
        self.assertFalse(self._mails(shipment, 'due today'))

    def test_the_customer_is_shown_the_rule(self):
        shipment = self._export()
        shipment.freight_docs_due_date = self._days(5)
        text = shipment._freight_docs_rule_text()
        self.assertIn("valid only if the documents arrive by", text)
        self.assertIn("carrier cancellation, rebooking or storage charges are billed to you", text)
        self.assertEqual(shipment._freight_docs_for_customer()['rule'], text)

    # ------------------------------------------------------------------
    def _booked(self, shipment, transit_days=4):
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids.filtered(lambda q: q.partner_id == self.carrier)
        quote.write({'freight_quote_amount': 800.0, 'freight_transit_days': transit_days})
        book_quote(quote)
        return quote

    def _replan(self, shipment, pickup, reason='docs', due=False):
        wizard = self.env['freight.replan.wizard'].create({
            'picking_id': shipment.id, 'reason': reason, 'new_pickup_date': pickup, 'new_docs_due_date': due})
        wizard.action_confirm()

    def test_replan_keeps_the_promise_recomputes_the_eta_and_tells_the_customer(self):
        shipment = self._export()
        self._booked(shipment, transit_days=4)
        first_pickup = shipment.scheduled_date
        shipment.freight_eta = first_pickup + timedelta(days=4)
        first_eta = shipment.freight_eta
        shipment.freight_docs_due_date = self._days(1)

        new_pickup = first_pickup + timedelta(days=10)
        self._replan(shipment, new_pickup)
        self.assertEqual(shipment.scheduled_date, new_pickup)
        self.assertEqual(shipment.freight_eta, new_pickup + timedelta(days=4), "the carrier's transit time again")
        self.assertEqual((shipment.freight_original_pickup_date, shipment.freight_original_eta),
                         (first_pickup, first_eta))
        self.assertEqual((shipment.freight_delay_reason, shipment.freight_delay_days), ('docs', 10))
        self.assertTrue(self._mails(shipment, 'New dates'), "the customer is told")
        self.assertTrue(any("Dates re-planned (Customer documents late)" in (m.body or '') for m in shipment.message_ids))

        self._replan(shipment, new_pickup + timedelta(days=5), reason='carrier')
        self.assertEqual((shipment.freight_original_pickup_date, shipment.freight_original_eta),
                         (first_pickup, first_eta), "only the first promise is kept")
        self.assertEqual((shipment.freight_delay_reason, shipment.freight_delay_days), ('carrier', 15))

    def test_replan_moves_the_legs(self):
        shipment = self._shipment([(self.furniture, 5)], mode='intermodal')
        Leg = self.env['freight.leg']
        start = fields.Datetime.to_datetime('2027-03-01 08:00:00')
        shipment.scheduled_date = start
        road, sea = Leg.create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.port.id,
             'planned_start': start, 'planned_end': start + timedelta(days=1)},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': self.depot.id,
             'planned_start': start + timedelta(days=2), 'planned_end': start + timedelta(days=12)}])
        self.assertEqual(shipment.freight_eta, sea.planned_end)
        self._replan(shipment, start + timedelta(days=7), reason='customs')
        self.assertEqual(road.planned_start, start + timedelta(days=7))
        self.assertEqual(sea.planned_end, start + timedelta(days=19))
        self.assertEqual(shipment.freight_eta, sea.planned_end, "the arrival follows the legs")

    def test_replan_rules(self):
        shipment = self._export()
        shipment.freight_docs_due_date = fields.Datetime.to_datetime('2027-03-01 08:00:00').date()
        earlier = shipment.scheduled_date - timedelta(days=3)
        with self.assertRaisesRegex(UserError, "new date for the documents"):
            self._replan(shipment, earlier)  # the old due date is after the new pickup
        self._replan(shipment, earlier, due=earlier.date())
        self.assertEqual(shipment.freight_docs_due_date, earlier.date())
        with self.assertRaisesRegex(UserError, "on or before the pickup date"):
            self._replan(shipment, earlier + timedelta(days=1), due=earlier.date() + timedelta(days=5))
        with self.assertRaisesRegex(UserError, "different from the current one"):
            self._replan(shipment, shipment.scheduled_date)
        with patch.object(type(shipment), '_freight_check_before_pickup', return_value=None), \
                patch.object(type(shipment), '_freight_check_customs', return_value=None):
            shipment.sudo().with_context(freight_skip_stage_check=True).freight_stage = 'in_transit'
        with self.assertRaisesRegex(UserError, "before the cargo is in transit"):
            shipment.action_freight_replan()

    def test_an_expired_price_is_warned_about(self):
        shipment = self._export()
        quote = self._booked(shipment)
        self.assertFalse(shipment._freight_replan_warnings())
        quote.freight_quote_valid_until = self._days(-2)
        self.assertIn("may change", shipment._freight_replan_warnings()[0])
