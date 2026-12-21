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
from datetime import date, timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import FreightDgCase, book_quote, move_to_stage
from .test_customer_docs import PDF_B64


@tagged('post_install', '-at_install')
class TestCustomerDocsRules(FreightDgCase):
    """Which papers the customer is asked for, how they are reviewed and when the quotation note follows."""

    def _international(self, mode='ocean'):
        shipment = self._shipment([(self.furniture, 5)], mode=mode)
        shipment.pickup_partner_id.country_id = self.env.ref('base.in')
        shipment.partner_id.country_id = self.env.ref('base.de')
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required',
                                       'freight_import_customs_required'])
        shipment.freight_payment_option = 'delivery'
        return shipment

    # the carrier's papers are not asked from the customer
    def test_the_bill_of_lading_and_air_waybill_are_not_asked_from_the_customer(self):
        for mode in ('ocean', 'air'):
            kinds = self._international(mode)._freight_required_customer_kinds()
            self.assertNotIn('bol', kinds)
            self.assertNotIn('awb', kinds)
            self.assertEqual(kinds, ['ci', 'pl'])

    # a carrier reporting on the portal is not held back by our customs paperwork
    def test_a_carrier_reporting_in_transit_is_not_blocked_by_customs(self):
        carrier = self._carrier('Portal Carrier')
        shipment = self._international()
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids.filtered(lambda q: q.partner_id == carrier)[:1] or shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        book_quote(quote)
        move_to_stage(shipment, 'picked_up')
        self.assertTrue(shipment._freight_customs_blocker(), "our own customs papers are missing")
        with self.assertRaises(UserError):
            shipment.write({'freight_stage': 'in_transit'})
        quote.freight_portal_set_stage('in_transit', quote.partner_id)
        self.assertEqual(shipment.freight_stage, 'in_transit')

    # the DG packaging certificates are reviewed and locked once verified
    def test_the_packaging_certificates_are_reviewed_and_locked_on_the_docs_page(self):
        shipment = self._shipment([(self.paint, 300)], mode='ocean')
        rows = {r['kind']: r for r in shipment._freight_portal_docs()}
        self.assertEqual({'dgun', 'dgpack'} & set(rows), {'dgun', 'dgpack'})
        self.assertEqual(rows['dgun']['status'], 'not_uploaded')
        shipment.action_freight_customer_upload('dgun', 'un.pdf', PDF_B64)
        rows = {r['kind']: r for r in shipment._freight_portal_docs()}
        self.assertEqual(rows['dgun']['status'], 'pending', "uploaded, to be verified by us")
        self.assertFalse(rows['dgun']['locked'])
        self.env['freight.dg.paper']._get(shipment, 'dgun').action_approve()
        rows = {r['kind']: r for r in shipment._freight_portal_docs()}
        self.assertEqual(rows['dgun']['status'], 'verified')
        self.assertTrue(rows['dgun']['locked'])
        with self.assertRaisesRegex(UserError, "already accepted"):
            shipment.action_freight_customer_upload('dgun', 'again.pdf', PDF_B64)
        shipment.action_freight_customer_upload('dgpack', 'pack.pdf', PDF_B64)
        self.env['freight.dg.paper']._get(shipment, 'dgpack').action_reject("The scan is not readable at all")
        row = next(r for r in shipment._freight_portal_docs() if r['kind'] == 'dgpack')
        self.assertEqual((row['status'], row['reason'], row['locked']),
                         ('rejected', "The scan is not readable at all", False))

    def test_the_container_packing_certificate_is_listed_only_by_sea(self):
        road = self._shipment([(self.paint, 300)], mode='ftl')
        kinds = [r['kind'] for r in road._freight_portal_docs()]
        self.assertIn('dgun', kinds)
        self.assertNotIn('dgpack', kinds)
        sea = self._shipment([(self.paint, 300)], mode='ocean')
        self.assertIn('dgpack', [r['kind'] for r in sea._freight_portal_docs()])

    # the DG declaration needs the certificate expiry, valid on the day it was signed
    def test_the_dg_declaration_needs_a_certificate_valid_on_the_declaration_date(self):
        shipment = self._shipment([(self.paint, 300)], mode='ocean')
        today = date.today()
        with self.assertRaises(UserError):  # the expiry date is required
            shipment.action_freight_customer_declare('Sam', 'TC-1', False, today)
        with self.assertRaisesRegex(UserError, "had expired"):
            shipment.action_freight_customer_declare('Sam', 'TC-1', today - timedelta(days=1), today)
        shipment.action_freight_customer_declare('Sam', 'TC-1', today + timedelta(days=30), today)
        self.assertEqual(shipment.freight_dg_declaration_status, 'done')
        shipment.freight_dg_signer_cert_expiry = today - timedelta(days=1)
        self.assertEqual(shipment.freight_dg_declaration_status, 'expired', "expired on the declaration date")
        shipment.freight_dg_declaration_date = today - timedelta(days=10)
        self.assertEqual(shipment.freight_dg_declaration_status, 'done', "still valid when it was signed")
        shipment.freight_dg_signer_cert_expiry = False
        self.assertEqual(shipment.freight_dg_declaration_status, 'missing')

    # the export papers are due before the leg that crosses the border
    def test_the_border_leg_is_the_first_one_that_changes_country(self):
        india, germany = self.env.ref('base.in'), self.env.ref('base.de')
        Partner = self.env['res.partner']
        shipment = self._shipment([(self.furniture, 5)], mode='intermodal')
        home = Partner.create({'name': 'Home Depot', 'country_id': india.id, 'city': 'Kochi'})
        port = Partner.create({'name': 'Home Port', 'country_id': india.id, 'city': 'Mumbai'})
        abroad = Partner.create({'name': 'Abroad Port', 'country_id': germany.id, 'city': 'Hamburg'})
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'origin_id': home.id, 'dest_id': port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'origin_id': port.id, 'dest_id': abroad.id},
        ])
        self.assertEqual(shipment._freight_border_leg(), legs[1], "the first leg stays inside the country")
        legs[0].dest_id = abroad
        self.assertEqual(shipment._freight_border_leg(), legs[0])
        legs.write({'origin_id': False, 'dest_id': False})
        self.assertEqual(shipment._freight_border_leg(), legs[0], "no country known: the first leg stands in")
