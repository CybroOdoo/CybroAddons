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
from odoo.tests import HttpCase, tagged

from .common import FreightDgCase, book_quote


@tagged('post_install', '-at_install')
class TestOptionsPage(FreightDgCase, HttpCase):
    """The customer opens the link from the e-mail, picks an option and sends it back."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.carrier_a = cls._carrier('Option Carrier A')
        cls.carrier_b = cls._carrier('Option Carrier B')
        cls.shipment = cls._shipment([(cls.furniture, 100)], mode='ocean')
        orders = cls.shipment._freight_request_quotes(carriers=cls.carrier_a | cls.carrier_b)
        for order, amount, days in zip(orders.sorted('id'), (1000.0, 1500.0), (6, 3)):
            order.freight_quote_amount = amount
            order.freight_transit_days = days
            order.freight_quote_margin = 100.0
        cls.quotes = orders.sorted('id')
        cls.link = cls.shipment._freight_options_link()

    def _path(self, suffix=''):
        return self.link.split('/freight', 1)[1].join(['/freight', suffix])

    def test_page_shows_the_options_and_hides_the_carriers(self):
        response = self.url_open(self._path())
        self.assertEqual(response.status_code, 200)
        self.assertIn('Option A', response.text)
        self.assertIn('Option B', response.text)
        self.assertNotIn('Option Carrier A', response.text)
        self.assertIn('Send my choice', response.text)

    def test_page_and_email_list_the_required_documents(self):
        self.assertTrue(self.shipment.freight_docs_data, "an ocean shipment needs customs papers")
        page = self.url_open(self._path()).text
        self.assertIn('Required documents', page)
        self.assertIn('Commercial Invoice', page)
        template = self.env.ref('freight_management_system.mail_template_freight_options')
        body = template._render_field('body_html', self.shipment.ids)[self.shipment.id]
        self.assertIn('Documents we need from you', body)
        self.assertIn('Commercial Invoice', body)

    def test_a_wrong_token_finds_nothing(self):
        bad = f"/freight/options/{self.shipment.id}/not-the-token"
        self.assertEqual(self.url_open(bad).status_code, 404)

    def test_choosing_records_the_choice_and_tells_the_salesperson(self):
        response = self.url_open(self._path('/choose'), data={
            'quote_id': self.quotes[1].id, 'name': 'Sam Buyer', 'note': 'Need it early',
            'csrf_token': http_csrf(self)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.shipment.freight_chosen_quote_id, self.quotes[1])
        self.assertEqual(self.shipment.freight_options_choice_by, 'Sam Buyer')
        self.assertEqual(self.shipment.freight_options_choice_note, 'Need it early')
        self.assertTrue(any('chose Option' in (m.body or '') for m in self.shipment.message_ids))
        console = self.env['stock.picking']._console_shipment(self.shipment.id)._console_options_choice()
        self.assertEqual(console['carrier'], 'Option Carrier B')
        self.assertTrue(console['can_select'])
        self.env['stock.picking'].freight_console_select_chosen(self.shipment.id)
        self.assertTrue(self.quotes[1].freight_is_selected)
        self.assertFalse(self.shipment._console_options_choice()['can_select'], "already selected: no button")

    def test_cannot_choose_an_option_that_is_not_offered(self):
        other = self._shipment([(self.furniture, 50)])
        foreign = other._freight_request_quotes(carriers=self.carrier_a)
        with self.assertRaises(Exception):
            self.shipment.action_freight_customer_choose(foreign.id)

    def test_closed_once_a_carrier_is_booked(self):
        book_quote(self.quotes[0])
        self.assertEqual(self.shipment._freight_options_page_state(), 'confirmed')
        response = self.url_open(self._path())
        self.assertIn('already confirmed', response.text)
        self.assertNotIn('Send my choice', response.text)

    def test_email_carries_the_link_and_no_attachment(self):
        template = self.env.ref('freight_management_system.mail_template_freight_options')
        self.assertFalse(template.report_template_ids)
        self.assertIn('_freight_options_link', template.body_html)
        body = template._render_field('body_html', self.shipment.ids)[self.shipment.id]
        self.assertIn(self.link, body)

    def test_page_lists_each_surcharge_in_its_own_currency(self):
        usd = self.env.ref('base.USD')
        self.shipment.write({'freight_surcharge_ids': [(0, 0, {
            'product_id': self.env.ref('freight_management_system.product_charge_fuel').id,
            'amount': 45.0, 'currency_id': usd.id, 'name': 'Fuel test surcharge'})]})
        page = self.url_open(self._path()).text
        self.assertIn('Fuel test surcharge', page)
        self.assertIn('45.00', page)
        body = self.env.ref('freight_management_system.mail_template_freight_options')._render_field(
            'body_html', self.shipment.ids)[self.shipment.id]
        self.assertIn('Fuel test surcharge', body)
        sheet = self.env['ir.actions.report']._render_qweb_html(
            'freight_management_system.report_freight_options', self.shipment.ids)[0].decode()
        self.assertIn('Fuel test surcharge', sheet)


def http_csrf(case):
    """A csrf token for a public POST (the page form carries one)."""
    html = case.url_open(case._path()).text
    marker = 'name="csrf_token" value="'
    return html.split(marker, 1)[1].split('"', 1)[0]
