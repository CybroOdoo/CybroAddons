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
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_freight_legs import TestFreightLegs


@tagged('post_install', '-at_install')
class TestMultiCurrency(TestFreightLegs):
    """An Indian company, a UAE customer, an intermodal shipment India to Germany: the Indian carrier quotes in
    INR, the German one in EUR, the customer is quoted in AED or USD."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company_currency = env.company.currency_id
        Currency = env['res.currency'].with_context(active_test=False)
        cls.cur = {code: Currency.search([('name', '=', code)], limit=1) for code in ('INR', 'EUR', 'AED', 'USD')}
        # units of each currency for one unit of the company currency, made up but not 1:1
        rates = {'INR': 80.0, 'EUR': 0.9, 'AED': 3.6, 'USD': 1.0}
        for code, currency in cls.cur.items():
            currency.active = True
            if currency != cls.company_currency:
                env['res.currency.rate'].search([('currency_id', '=', currency.id)]).unlink()
                env['res.currency.rate'].create({'currency_id': currency.id, 'rate': rates[code],
                                                 'name': fields.Date.today(), 'company_id': env.company.id})
        cls.drayage.property_purchase_currency_id = cls.cur['INR']
        cls.last_mile.property_purchase_currency_id = cls.cur['EUR']
        cls.ocean.property_purchase_currency_id = cls.cur['USD']
        cls.shipment.freight_budget_currency_id = cls.cur['AED']

    def _convert(self, amount, source, target):
        return source._convert(amount, target, self.env.company, fields.Date.today())

    def test_carrier_currency_starts_the_quote(self):
        legs = self._add_legs()
        legs[0].action_request_quotes()
        quote = legs[0].quote_ids.filtered(lambda q: q.partner_id == self.drayage)
        self.assertEqual(quote.currency_id, self.cur['INR'])

    def test_each_leg_in_its_own_currency_totals_in_company_currency(self):
        legs = self._add_legs()
        quotes = self._book_all(legs)  # 1000 INR, 5000 USD, 800 EUR
        self.assertEqual([q.currency_id.name for q in quotes], ['INR', 'USD', 'EUR'])
        expected = sum(self._convert(q.amount_untaxed, q.currency_id, self.company_currency) for q in quotes)
        self.assertAlmostEqual(self.shipment.freight_cost, expected, places=2)
        self.assertNotAlmostEqual(self.shipment.freight_cost, 6800.0, places=0, msg="not a sum of mixed currencies")
        self.assertAlmostEqual(legs[0].cost, self._convert(1000.0, self.cur['INR'], self.company_currency), places=2)

    def test_cheapest_quote_is_compared_in_one_currency(self):
        legs = self._add_legs()
        legs[0].action_request_quotes()
        a = legs[0].quote_ids.filtered(lambda q: q.partner_id == self.drayage)
        b = legs[0].quote_ids.filtered(lambda q: q.partner_id == self.last_mile)
        a.freight_quote_amount = 100.0         # INR, a little
        b.freight_quote_amount = 500.0         # EUR, hundreds of dollars
        self.assertLess(a.freight_amount_company, b.freight_amount_company)
        self.assertAlmostEqual(self.shipment.freight_quote_min, a.freight_amount_company, places=2)

    def test_customer_quotation_in_customer_currency_and_switch_to_usd(self):
        legs = self._add_legs()
        self._book_all(legs)
        self.shipment.action_freight_create_customer_quote()
        order = self.shipment.freight_sale_id
        self.assertEqual(order.currency_id, self.cur['AED'])
        cost_aed = self._convert(self.shipment.freight_cost, self.company_currency, self.cur['AED'])
        line = order.order_line.filtered(lambda rec: rec.product_id == self.env.ref('freight_management_system.product_charge_line_haul'))
        self.assertAlmostEqual(line.price_unit, cost_aed, delta=0.05)
        total_aed = order.amount_untaxed
        # the same quotation shown in USD
        self.shipment.action_freight_set_quote_currency(self.cur['USD'].id)
        self.assertEqual(order.currency_id, self.cur['USD'])
        self.assertEqual(self.shipment.freight_budget_currency_id, self.cur['USD'])
        self.assertAlmostEqual(order.amount_untaxed, self._convert(total_aed, self.cur['AED'], self.cur['USD']), delta=0.1)

    def test_currency_cannot_change_after_the_customer_confirmed(self):
        legs = self._add_legs()
        self._book_all(legs)
        self.shipment.action_freight_create_customer_quote()
        self.shipment.freight_sale_id.action_confirm()
        with self.assertRaises(UserError):
            self.shipment.action_freight_set_quote_currency(self.cur['USD'].id)

    def test_missing_exchange_rate_stops_the_quotation(self):
        legs = self._add_legs()
        self._book_all(legs)
        self.env['res.currency.rate'].search([('currency_id', '=', self.cur['EUR'].id)]).unlink()
        self.assertTrue(legs[2].booked_quote_id.freight_rate_missing)
        with self.assertRaises(UserError):
            self.shipment.action_freight_create_customer_quote()

    def test_customs_broker_bills_in_its_own_currency(self):
        broker = self.env['res.partner'].create({
            'name': 'Hamburg CHA', 'is_company': True, 'freight_is_broker': True,
            'property_purchase_currency_id': self.cur['EUR'].id})
        s = self.shipment
        s.write({'freight_customs_by': 'broker', 'freight_broker_id': broker.id, 'freight_customs_fee': 400.0,
                 'freight_customs_fee_currency_id': self.cur['AED'].id, 'freight_customs_cost': 50.0, 'freight_customs_cost_currency_id': self.cur['EUR'].id})
        company = self.company_currency
        expected = self._convert(400.0, self.cur['AED'], company) - self._convert(50.0, self.cur['EUR'], company)
        self.assertAlmostEqual(s.freight_customs_margin, expected, places=2)  # company currency, own currencies
        if not self.env['account.journal'].search([('type', '=', 'purchase'), ('company_id', '=', self.env.company.id)]):
            return  # no accounting set up in this database: the margin above is what this test can check
        bill = self.env['account.move'].browse(s.action_freight_create_broker_bill()['res_id'])
        self.assertEqual(bill.currency_id, self.cur['EUR'])
        self.assertAlmostEqual(bill.amount_untaxed, 50.0)

    def test_console_quote_currency_and_partner_currency(self):
        legs = self._add_legs()
        legs[0].action_request_quotes()
        quote = legs[0].quote_ids.filtered(lambda q: q.partner_id == self.drayage)
        self.Picking.freight_console_update_quote(quote.id, 2000.0, 3, None, None, None, self.cur['AED'].id)
        self.assertEqual(quote.currency_id, self.cur['AED'])
        data = self.Picking._console_quote(quote)
        self.assertEqual(data['currency_id'], self.cur['AED'].id)
        self.assertAlmostEqual(data['amount_company'], self._convert(2000.0, self.cur['AED'], self.company_currency), places=2)
        german = self.Picking.freight_console_save_partner('carrier', {
            'name': 'Hamburg Haulage', 'country_id': self.env.ref('base.de').id})
        self.assertEqual(self.env['res.partner'].browse(german['id']).property_purchase_currency_id, self.cur['EUR'])

    def test_customer_default_currency_from_country(self):
        uae = self.env['res.partner'].create({'name': 'Dubai Trading', 'is_company': True,
                                               'country_id': self.env.ref('base.ae').id})
        shipment = self.Picking.browse(self.Picking.freight_console_save(False, {
            'customer_id': uae.id, 'pickup_id': self.factory.id, 'delivery_id': self.warehouse.id, 'mode': 'ftl',
            'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': self.product.id, 'qty': 1, 'weight': 100, 'volume': 1}]}))
        self.assertEqual(shipment.freight_budget_currency_id, uae.property_product_pricelist.currency_id or self.cur['AED'])

    def test_company_currency_values_under_the_fields(self):
        s = self.shipment
        s.write({'freight_customer_budget': 3600.0, 'freight_customs_fee': 360.0, 'freight_customs_fee_currency_id': self.cur['AED'].id,
                 'freight_customs_cost': 90.0,
                 'freight_customs_cost_currency_id': self.cur['EUR'].id})
        convert = self._convert
        self.assertAlmostEqual(s.freight_customer_budget_company, convert(3600.0, self.cur['AED'], self.company_currency), places=2)
        self.assertAlmostEqual(s.freight_customs_fee_company, convert(360.0, self.cur['AED'], self.company_currency), places=2)
        self.assertAlmostEqual(s.freight_customs_cost_company, convert(90.0, self.cur['EUR'], self.company_currency), places=2)

    def test_customs_charge_has_its_own_currency_and_budget_is_not_touched(self):
        s = self.shipment
        # customs only exists for cargo that crosses a border
        s.pickup_partner_id.country_id = self.env.ref('base.in')
        s.partner_id.country_id = self.env.ref('base.ae')
        s.write({'freight_customer_budget': 5000.0, 'freight_customs_by': 'own', 'freight_customs_fee': 1000.0,
                 'freight_customs_fee_currency_id': self.cur['INR'].id})
        line = s.freight_surcharge_ids.filtered(lambda x: x.source == 'customs')
        self.assertEqual((line.amount, line.currency_id), (1000.0, self.cur['INR']), "the surcharge keeps its own currency")
        self.assertAlmostEqual(line.amount_budget, self._convert(1000.0, self.cur['INR'], self.cur['AED']), delta=0.01)
        self.assertAlmostEqual(s.freight_surcharge_total, line.amount_budget, delta=0.01)
        self.assertEqual(s.freight_customs_fee, 1000.0, "the charge keeps the amount and currency entered")
        self.assertEqual(s.freight_customs_fee_currency_id, self.cur['INR'])
        # changing the customer's currency does not touch the budget number or the clearance charge
        s.action_freight_set_quote_currency(self.cur['USD'].id)
        self.assertEqual(s.freight_customer_budget, 5000.0)
        self.assertEqual(s.freight_customs_fee, 1000.0)
        self.assertEqual(s.freight_customs_fee_currency_id, self.cur['INR'])

    def test_margin_and_surcharge_in_their_own_currency(self):
        s = self.shipment
        s.freight_customer_budget = 5000.0
        quote = s.freight_quote_ids[:1] if s.freight_quote_ids else False
        if not quote:
            s.action_freight_request_quotes()
            quote = s.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        budget = s.freight_budget_currency_id
        self.assertEqual(quote.freight_quote_margin_currency_id, budget, "the margin starts in the budget currency")
        quote.write({'freight_quote_margin': 8000.0, 'freight_quote_margin_currency_id': self.cur['INR'].id})
        self.assertAlmostEqual(
            quote.freight_quote_margin_budget, self._convert(8000.0, self.cur['INR'], budget), delta=0.01)
        before = quote.freight_customer_price
        s.write({'freight_surcharge_ids': [(0, 0, {
            'product_id': self.env.ref('freight_management_system.product_charge_fuel').id,
            'amount': 100.0, 'currency_id': self.cur['USD'].id})]})
        extra = self._convert(100.0, self.cur['USD'], budget)
        self.assertAlmostEqual(quote.freight_customer_price - before, extra, delta=0.01)
        s.action_freight_set_quote_currency(self.cur['USD'].id)
        self.assertEqual(quote.freight_quote_margin, 8000.0)
        self.assertEqual(quote.freight_quote_margin_currency_id, self.cur['INR'])
