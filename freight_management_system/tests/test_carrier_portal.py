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
from datetime import timedelta
from urllib.parse import unquote_plus

from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import book_quote


@tagged('post_install', '-at_install')
class TestCarrierPortal(HttpCase):
    """A carrier answers a quote request and runs the booked load through the portal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        Partner = env['res.partner']
        cls.carrier = Partner.create({'name': 'Portal Haulage', 'is_freight_carrier': True, 'is_company': True,
                                      'email': 'dispatch@portal-haulage.example.com'})
        cls.other_carrier = Partner.create({'name': 'Rival Lines', 'is_freight_carrier': True, 'is_company': True,
                                            'email': 'ops@rival.example.com'})
        cls.dispatcher = Partner.create({'name': 'Dana Dispatcher', 'parent_id': cls.carrier.id,
                                         'email': 'dana@portal-haulage.example.com'})
        cls.portal_user = new_test_user(env, login='portal_haulage', groups='base.group_portal',
                                        partner_id=cls.dispatcher.id)
        customer = Partner.create({'name': 'Secret Customer Inc', 'is_company': True})
        pickup = Partner.create({'name': 'Plant A', 'street': '1 Mill Road', 'city': 'Springfield'})
        delivery = Partner.create({'name': 'DC B', 'street': '9 Dock Lane', 'city': 'Shelbyville'})
        commodity = env['product.product'].create({
            'name': 'Test Pallets', 'type': 'consu', 'is_storable': False, 'weight': 400, 'volume': 1.5,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id,
        })
        Picking = env['stock.picking']
        shipment_id = Picking.freight_console_save(False, {
            'customer_id': customer.id, 'pickup_id': pickup.id, 'delivery_id': delivery.id, 'mode': 'ftl',
            'cargo': [{'product_id': commodity.id, 'qty': 3, 'weight': 1200, 'volume': 4.5}],
        })
        cls.shipment = Picking.browse(shipment_id)
        # only our two carriers are asked
        env['res.partner'].search([('is_freight_carrier', '=', True),
                                   ('id', 'not in', (cls.carrier | cls.other_carrier).ids)]).is_freight_carrier = False
        cls.shipment.action_freight_request_quotes()
        cls.job = cls.shipment.freight_quote_ids.filtered(lambda q: q.partner_id == cls.carrier)
        cls.rival_job = cls.shipment.freight_quote_ids.filtered(lambda q: q.partner_id == cls.other_carrier)

    def _post(self, path, data, token=None):
        data = dict(data, csrf_token=self.csrf_token())
        if token:
            data['access_token'] = token
        return self.url_open(path, data=data)

    def test_carrier_flow_with_token_link(self):
        job = self.job
        self.assertEqual(job.access_url, f'/my/freight/job/{job.id}')
        self.assertEqual(job.state, 'sent', "the request e-mail marks the RFQ as sent")
        token = job._portal_ensure_token()
        self.authenticate(None, None)

        # the request page: lane and cargo, but not the customer nor full addresses
        page = self.url_open(f'/my/freight/job/{job.id}?access_token={token}')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Send your price', page.text)
        self.assertIn('Springfield', page.text)
        self.assertNotIn('Secret Customer', page.text)
        self.assertNotIn('1 Mill Road', page.text)

        # send a price
        self._post(f'/my/freight/job/{job.id}/quote', {'amount': '1450.50', 'transit_days': '2', 'note': 'Valid 7 days'}, token)
        job.invalidate_recordset()
        self.assertAlmostEqual(job.amount_untaxed, 1450.50)
        self.assertEqual(job.freight_transit_days, 2)
        self.assertTrue(job.freight_quote_submitted)
        self.assertEqual(job._freight_portal_status(), 'quoted')

        # a wrong status is refused with a message, nothing changes
        res = self._post(f'/my/freight/job/{job.id}/status', {'stage': 'delivered'}, token)
        self.assertIn('error=', res.url)

        # the team books this carrier: the rival's request closes
        book_quote(job)
        self.assertEqual(self.rival_job.state, 'cancel')
        page = self.url_open(f'/my/freight/job/{job.id}?access_token={token}')
        self.assertIn('Confirm booking', page.text)
        self.assertIn('1 Mill Road', page.text, "full addresses once booked")
        self.assertNotIn('Secret Customer', page.text)

        # confirm, picked up, tracking, documents, delivered, invoice
        for stage in ('confirmed', 'picked_up'):
            self._post(f'/my/freight/job/{job.id}/status', {'stage': stage}, token)
            self.shipment.invalidate_recordset()
            self.assertEqual(self.shipment.freight_stage, stage)
        # the carrier issues the lorry receipt: it is asked for, on the same page, before the load is in transit
        res = self._post(f'/my/freight/job/{job.id}/status', {'stage': 'in_transit'}, token)
        self.assertIn('error=', res.url)
        self.assertIn("upload the lorry receipt", unquote_plus(res.url))
        self.assertIn('Lorry Receipt', res.text, "the upload is on the same page")
        self.shipment.invalidate_recordset()
        self.assertEqual(self.shipment.freight_stage, 'picked_up')
        self.url_open(f'/my/freight/job/{job.id}/document', data={
            'csrf_token': self.csrf_token(), 'access_token': token, 'kind': 'bol'},
            files={'file': ('lr.pdf', b'%PDF-1.4 lr', 'application/pdf')})
        self._post(f'/my/freight/job/{job.id}/status', {'stage': 'in_transit'}, token)
        self.shipment.invalidate_recordset()
        self.assertEqual(self.shipment.freight_stage, 'in_transit')
        # an ETA after the pickup: a date written into the test ends up before it one day
        self.shipment.invalidate_recordset()
        eta = (self.shipment.scheduled_date + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M')
        res = self._post(f'/my/freight/job/{job.id}/tracking', {'eta': eta, 'tracking_ref': 'PRO-778899'}, token)
        self.assertNotIn('error=', res.url, res.url)
        self.shipment.invalidate_recordset()
        self.assertEqual(self.shipment.freight_tracking_ref, 'PRO-778899')
        self.assertTrue(self.shipment.freight_eta)

        # a 1x1 PNG: a photo of the signed delivery receipt
        pod = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
        self.url_open(f'/my/freight/job/{job.id}/document', data={
            'csrf_token': self.csrf_token(), 'access_token': token, 'kind': 'pod'},
            files={'file': ('pod.png', pod, 'image/png')})
        self.shipment.invalidate_recordset()
        self.assertEqual(self.shipment.freight_pod_file.content, pod)
        self.assertEqual(self.shipment.freight_pod_status, 'done')

        self._post(f'/my/freight/job/{job.id}/status', {'stage': 'delivered'}, token)
        self.shipment.invalidate_recordset()
        self.assertEqual(self.shipment.freight_stage, 'delivered')

        self._post(f'/my/freight/job/{job.id}/bill', {'amount': '1500', 'reference': 'INV-2026-77'}, token)
        bill = job._freight_portal_bills()
        self.assertEqual(len(bill), 1)
        self.assertEqual(bill.ref, 'INV-2026-77')
        self.assertEqual(bill.state, 'draft', "the accounting team posts carrier bills")
        self.assertAlmostEqual(bill.amount_untaxed, 1500)
        # only one bill per load
        res = self._post(f'/my/freight/job/{job.id}/bill', {'amount': '10', 'reference': 'X'}, token)
        self.assertIn('error=', res.url)
        self.assertEqual(len(job._freight_portal_bills()), 1)

        # the shipment log shows what the carrier did
        bodies = ' '.join(self.shipment.message_ids.mapped('body'))
        self.assertIn('Quoted', bodies)
        self.assertIn('reported', bodies)

    def test_portal_user_sees_only_own_jobs(self):
        self.authenticate('portal_haulage', 'portal_haulage')
        listing = self.url_open('/my/freight/jobs?filterby=requests')
        self.assertEqual(listing.status_code, 200)
        self.assertIn(self.job.name, listing.text)
        self.assertNotIn(self.rival_job.name, listing.text)
        # own job opens without a token; the rival's redirects away
        self.assertIn('Send your price', self.url_open(f'/my/freight/job/{self.job.id}').text)
        res = self.url_open(f'/my/freight/job/{self.rival_job.id}')
        self.assertNotIn('Send your price', res.text)
        # and cannot be priced
        self._post(f'/my/freight/job/{self.rival_job.id}/quote', {'amount': '1'})
        self.rival_job.invalidate_recordset()
        self.assertFalse(self.rival_job.freight_quote_submitted)
        # counters for the /my cards
        counts = self.make_jsonrpc_request('/my/counters', {'counters': {'freight_request_count': 'vendor_category'}})
        self.assertEqual(counts['freight_request_count'], 1)

    def test_portal_upload_validation(self):
        """Carrier portal validates uploaded file extension and magic bytes."""
        self.job.write({'freight_quote_amount': 1200})
        book_quote(self.job)
        author = self.job.partner_id

        # Valid PDF succeeds
        self.job.freight_portal_upload('bol', 'bol.pdf', b'%PDF-1.4\n%Valid BOL\n', author)
        self.assertEqual(self.shipment.freight_bol_filename, 'bol.pdf')

        # Wrong extension rejected
        with self.assertRaises(UserError):
            self.job.freight_portal_upload('pod', 'pod.exe', b'%PDF-1.4\n', author)

        # Spoofed content not matching extension rejected
        with self.assertRaises(UserError):
            self.job.freight_portal_upload('pod', 'fake.pdf', b'NOT_A_PDF_HEADER', author)

    def test_portal_bol_label_by_mode(self):
        """Road shipments (ftl/ltl) label 'bol' as 'Lorry Receipt / Bill of lading'; other modes keep 'Bill of lading'."""
        self.shipment.freight_mode = 'ftl'
        self.assertEqual(self.job._freight_portal_doc_label('bol'), "Lorry Receipt / Bill of lading")
        self.shipment.freight_mode = 'ltl'
        self.assertEqual(self.job._freight_portal_doc_label('bol'), "Lorry Receipt / Bill of lading")
        self.shipment.freight_mode = 'air'
        self.assertEqual(self.job._freight_portal_doc_label('bol'), "Bill of lading")
