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

from odoo import api, fields, models


class StockPickingDemo(models.Model):
    """Demo shipments: loaded once by ``demo/freight_demo.xml``, never called at run time."""

    _inherit = 'stock.picking'

    @api.model
    def _freight_load_demo(self):
        """Create two sample shipments on top of the demo partners and rates of ``freight_demo.xml``.

        * a domestic shipment inside India (Pune to Delhi) with an advance payment, a fuel surcharge in
          rupees and a selected carrier quote with a margin, quoted to the customer;
        * an intermodal shipment from India to the UAE through Germany, with a carrier per leg quoting in
          its own currency, the customs fee in rupees and the customer's budget in dirhams.
        """
        ref = self.env.ref
        today = fields.Date.context_today(self)
        pickup_day = (today + timedelta(days=10)).strftime('%Y-%m-%d 08:00:00')
        inr, eur, usd, aed = ref('base.INR'), ref('base.EUR'), ref('base.USD'), ref('base.AED')
        fuel = ref('freight_management_system.product_charge_fuel')

        domestic = self.browse(self.freight_console_save(False, {
            'customer_id': ref('freight_management_system.demo_customer_india').id,
            'pickup_id': ref('freight_management_system.demo_site_pune').id,
            'delivery_id': ref('freight_management_system.demo_site_delhi').id,
            'mode': 'ftl', 'pickup_date': pickup_day,
            'payment_option': 'partial', 'advance_percent': 30,
            'customer_budget': 150000, 'budget_currency_id': inr.id,
            'cargo': [{'product_id': ref('freight_management_system.product_cargo_machinery').id,
                       'qty': 4, 'weight': 1200, 'volume': 6}],
        }))
        domestic.freight_docs_due_date = today + timedelta(days=5)
        domestic.action_freight_request_quotes()
        quote = domestic.freight_quote_ids.filtered(
            lambda q: q.partner_id == ref('freight_management_system.demo_carrier_india'))[:1]
        if quote:
            self.freight_console_update_quote(quote.id, 82000, 3, 9000, None, 0, inr.id, inr.id)
        self.freight_console_add_surcharge(domestic.id, fuel.id, 2500, inr.id)
        # the order of the flow: the carrier rate is selected and the customer quoted; the carrier is booked only
        # after the customer accepts (the demo stops at the quotation)
        if quote:
            quote.action_freight_select()
            domestic.action_freight_create_customer_quote()

        abroad = self.browse(self.freight_console_save(False, {
            'customer_id': ref('freight_management_system.demo_customer_uae').id,
            'pickup_id': ref('freight_management_system.demo_site_pune').id,
            'delivery_id': ref('freight_management_system.demo_site_berlin').id,
            'mode': 'intermodal', 'pickup_date': pickup_day,
            'payment_option': 'now',
            'customer_budget': 40000, 'budget_currency_id': aed.id,
            'cargo': [{'product_id': ref('freight_management_system.product_cargo_textiles').id,
                       'qty': 20, 'weight': 3000, 'volume': 18}],
        }))
        Leg = self.env['freight.leg']
        legs = Leg.create([
            {'picking_id': abroad.id, 'mode': 'ftl', 'dest_id': ref('freight_management_system.demo_site_mumbai_port').id},
            {'picking_id': abroad.id, 'mode': 'ocean', 'dest_id': ref('freight_management_system.demo_site_hamburg_port').id},
            {'picking_id': abroad.id, 'mode': 'ftl', 'dest_id': ref('freight_management_system.demo_site_berlin').id},
        ])
        abroad.write({
            'freight_customs_by': 'broker', 'freight_broker_id': ref('freight_management_system.demo_broker_india').id,
            'freight_customs_fee': 18000, 'freight_customs_fee_currency_id': inr.id,
            'freight_docs_due_date': today + timedelta(days=6),
        })
        # every leg is priced by the carrier of its own country, in that carrier's currency
        prices = (
            ('demo_carrier_india', 45000, inr, 2),
            ('demo_carrier_ocean', 1400, usd, 21),
            ('demo_carrier_germany', 650, eur, 2),
        )
        for leg, (carrier_xmlid, amount, currency, days) in zip(legs, prices):
            leg.action_request_quotes()
            leg_quote = leg.quote_ids.filtered(lambda q: q.partner_id == ref(f'freight_management_system.{carrier_xmlid}'))[:1]
            if leg_quote:
                self.freight_console_update_quote(
                    leg_quote.id, amount, days, amount * 0.1, None, 0, currency.id, currency.id)
        self.freight_console_add_surcharge(abroad.id, fuel.id, 120, usd.id)
        if all(leg.quote_ids.filtered(lambda q: q.amount_untaxed > 0) for leg in legs):
            abroad.action_freight_book_option('legs')  # selects the carrier of every leg
            abroad.action_freight_create_customer_quote()
        return True
