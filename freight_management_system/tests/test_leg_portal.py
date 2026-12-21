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
from odoo.fields import Datetime
from odoo.tests import HttpCase, tagged

from .common import book_quote


@tagged('post_install', '-at_install')
class TestLegCarrierPortal(HttpCase):
    """On an intermodal shipment the carrier portal job is one leg: its page and its updates."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        Partner = env['res.partner']
        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        cls.trucker = Partner.create({'name': 'Port Trucker', 'is_freight_carrier': True, 'is_company': True,
                                      'email': 'ops@port-trucker.example.com'})
        cls.liner = Partner.create({'name': 'Sea Liner', 'is_freight_carrier': True, 'is_company': True,
                                    'email': 'ops@sea-liner.example.com'})
        customer = Partner.create({'name': 'Hidden Customer Inc', 'is_company': True})
        factory = Partner.create({'name': 'Plant', 'street': '5 Works Road', 'city': 'Springfield'})
        port = Partner.create({'name': 'Container Port', 'street': '1 Quay', 'city': 'Portville'})
        depot = Partner.create({'name': 'Depot', 'street': '9 Dock Lane', 'city': 'Shelbyville'})
        product = env['product.product'].create({
            'name': 'Leg Pallets', 'type': 'consu', 'is_storable': False, 'weight': 100, 'volume': 1,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id})
        Picking = env['stock.picking']
        cls.shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': customer.id, 'pickup_id': factory.id, 'delivery_id': depot.id, 'mode': 'intermodal',
            'pickup_date': '2027-05-03 08:00:00',
            'cargo': [{'product_id': product.id, 'qty': 1, 'weight': 100, 'volume': 1}],
        }))
        cls.leg1, cls.leg2 = env['freight.leg'].create([
            {'picking_id': cls.shipment.id, 'mode': 'ftl', 'dest_id': port.id},
            {'picking_id': cls.shipment.id, 'mode': 'ocean', 'dest_id': depot.id},
        ])
        cls.leg1.action_request_quotes()
        cls.leg2.action_request_quotes()
        cls.job1 = cls.leg1.quote_ids.filtered(lambda q: q.partner_id == cls.trucker)
        cls.job2 = cls.leg2.quote_ids.filtered(lambda q: q.partner_id == cls.liner)

    def _post(self, path, data, token):
        return self.url_open(path, data=dict(data, csrf_token=self.csrf_token(), access_token=token))

    def test_leg_job_page_and_updates(self):
        job = self.job2
        self.assertEqual(job.freight_leg_id, self.leg2)
        token = job._portal_ensure_token()
        self.authenticate(None, None)

        # the request page: this leg's lane and mode, not the customer
        page = self.url_open(f'/my/freight/job/{job.id}?access_token={token}')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Send your price', page.text)
        self.assertIn('Leg 2 of 2', page.text)
        self.assertIn('Portville', page.text)
        self.assertNotIn('Hidden Customer', page.text)
        self.assertNotIn('1 Quay', page.text, "full addresses only once booked")

        # price it, get booked
        self._post(f'/my/freight/job/{job.id}/quote', {'amount': '4200', 'transit_days': '18'}, token)
        job.invalidate_recordset()
        self.assertEqual(job.amount_untaxed, 4200.0)
        book_quote(job)
        page = self.url_open(f'/my/freight/job/{job.id}?access_token={token}')
        self.assertIn('Confirm booking', page.text)
        self.assertIn('1 Quay', page.text, "the leg's own addresses once booked")
        self.assertIn('Bill of Lading no.', page.text, "the label of this leg's mode")

        # confirming and tracking go to the leg
        self._post(f'/my/freight/job/{job.id}/status', {'stage': 'confirmed'}, token)
        self.leg2.invalidate_recordset()
        self.assertEqual(self.leg2.stage, 'confirmed')
        self.assertEqual(self.leg1.stage, 'quoting', "the other leg is untouched")
        # the ocean leg cannot start before the truck has arrived: a message, nothing changes
        res = self._post(f'/my/freight/job/{job.id}/status', {'stage': 'picked_up'}, token)
        self.assertIn('error=', res.url)
        self._post(f'/my/freight/job/{job.id}/tracking', {'eta': '2027-06-01T10:00', 'tracking_ref': 'BL-5521'}, token)
        self.leg2.invalidate_recordset()
        self.assertEqual(self.leg2.tracking_ref, 'BL-5521')
        self.assertEqual(self.leg2.planned_end, Datetime.to_datetime('2027-06-01 10:00:00'))
        self.assertFalse(self.shipment.freight_tracking_ref, "the shipment shows the leg the cargo is on")

        self.assertFalse(job.freight_job_delivered)
