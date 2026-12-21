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

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestNewDatesPage(FreightDgCase, HttpCase):
    """After a re-plan the customer accepts the new dates, or asks to cancel: nothing is cancelled by itself."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer.email = 'buyer@example.com'
        cls.shipment = cls._shipment([(cls.furniture, 100)], mode='ftl')
        cls.shipment.freight_sale_id = cls.env['sale.order'].create({
            'partner_id': cls.customer.id,
            'order_line': [Command.create({'product_id': cls.furniture.product_id.id, 'product_uom_qty': 1,
                                           'price_unit': 100.0})]})
        cls.shipment.freight_sale_id.action_confirm()
        cls.link = cls.shipment._freight_dates_link()

    def _path(self, suffix=''):
        return '/freight' + self.link.split('/freight', 1)[1] + suffix

    def _csrf(self):
        return self.url_open(self._path()).text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

    def _replan(self, ask=True):
        wizard = self.env['freight.replan.wizard'].create({
            'picking_id': self.shipment.id, 'reason': 'docs', 'ask_customer': ask,
            'new_pickup_date': self.shipment.scheduled_date + timedelta(days=6)})
        wizard.action_confirm()

    def test_a_replan_asks_the_customer_who_accepts_on_the_page(self):
        self._replan()
        shipment = self.shipment
        self.assertEqual(shipment.freight_dates_confirm, 'pending')
        mail = self.env['mail.mail'].search([('res_id', '=', shipment.id), ('subject', 'ilike', 'New dates')])
        self.assertIn('Accept the new dates', mail.body_html)
        self.assertIn(self.link, mail.body_html)
        page = self.url_open(self._path())
        self.assertIn('Accept the new dates', page.text)
        self.assertIn('Request cancellation', page.text)
        res = self.url_open(self._path('/accept'), data={'csrf_token': self._csrf()})
        self.assertIn('you accepted the new dates', res.text)
        shipment.invalidate_recordset()
        self.assertEqual(shipment.freight_dates_confirm, 'accepted')
        self.assertTrue(shipment.freight_dates_confirm_date)

    def test_a_replan_can_skip_asking(self):
        self._replan(ask=False)
        self.assertEqual(self.shipment.freight_dates_confirm, 'none')

    def test_asking_to_cancel_only_tells_the_salesperson(self):
        shipment = self.shipment
        csrf = self._csrf()
        res = self.url_open(self._path('/cancel'), data={'csrf_token': csrf, 'reason': 'The plan changed'})
        self.assertIn('We received your request', res.text)
        shipment.invalidate_recordset()
        self.assertTrue(shipment.freight_cancel_requested)
        self.assertEqual(shipment.freight_cancel_request_reason, 'The plan changed')
        self.assertNotEqual(shipment.state, 'cancel', "nothing is cancelled by itself")
        self.assertEqual(shipment.freight_sale_id.state, 'sale')
        activity = self.env['mail.activity'].search([('res_id', '=', shipment.id), ('res_model', '=', 'stock.picking'),
                                                     ('summary', '=', 'The customer asked to cancel')])
        self.assertEqual(len(activity), 1)
        # a second request is not taken twice
        self.url_open(self._path('/cancel'), data={'csrf_token': csrf, 'reason': 'again please'})
        self.assertEqual(shipment.freight_cancel_request_reason, 'The plan changed')

    def test_cancelling_is_refused_without_a_reason_or_after_pickup(self):
        with self.assertRaisesRegex(Exception, "why you want to cancel"):
            self.shipment.action_freight_request_cancellation(' ')
        with patch.object(type(self.shipment), '_freight_check_before_pickup', return_value=None):
            self.shipment.sudo().with_context(freight_skip_stage_check=True).freight_stage = 'picked_up'
        self.assertFalse(self.shipment._freight_customer_can_cancel())
        with self.assertRaisesRegex(Exception, "can no longer be cancelled online"):
            self.shipment.action_freight_request_cancellation('too late')

    def test_a_wrong_link_is_not_found(self):
        self.assertEqual(self.url_open('/freight/dates/%s/nope' % self.shipment.id).status_code, 404)

    def test_the_order_page_has_the_request_button(self):
        order = self.shipment.freight_sale_id
        order._portal_ensure_token()
        page = self.url_open(f'{order.get_portal_url()}')
        self.assertIn('Request cancellation', page.text)
