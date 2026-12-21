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
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import FreightDgCase, add_transport_doc, allow_booking, book_quote, move_to_stage


@tagged('post_install', '-at_install')
class TestTransportDocument(FreightDgCase):
    """The cargo is not in transit without the transport document of its mode (air waybill, bill of lading,
    lorry receipt...)."""

    PDF = base64.b64encode(b'%PDF-1.4 transport document').decode()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.carrier = cls._carrier('Transport Doc Carrier', modes=('ftl', 'ocean', 'air'))

    def _picked_up(self, mode):
        shipment = self._shipment([(self.furniture, 5)], mode=mode)
        shipment.freight_payment_option = 'delivery'  # no prepayment in the way
        # air and sea cargo has its clearance on file: this is about the transport document only
        shipment.write({'freight_customs_file': self.PDF, 'freight_customs_filename': 'declaration.pdf'})
        move_to_stage(shipment, 'picked_up', transport_doc=False)
        self.assertEqual(shipment.freight_stage, 'picked_up')
        return shipment

    def test_air_needs_the_air_waybill(self):
        shipment = self._picked_up('air')
        with self.assertRaisesRegex(UserError, r"Upload the Air Waybill before the cargo is in transit\."):
            shipment.write({'freight_stage': 'in_transit'})
        # the console and the buttons obey the same rule
        with self.assertRaisesRegex(UserError, "Air Waybill"):
            self.env['stock.picking'].freight_console_set_stage(shipment.id, 'in_transit')
        with self.assertRaisesRegex(UserError, "Air Waybill"):
            shipment.action_freight_in_transit()
        shipment.write({'freight_bol_file': self.PDF, 'freight_bol_filename': 'bol.pdf'})
        with self.assertRaisesRegex(UserError, "Air Waybill"):
            shipment.write({'freight_stage': 'in_transit'})  # a bill of lading is not an air waybill
        self.assertEqual(shipment.freight_stage, 'picked_up')
        shipment.write({'freight_awb_file': self.PDF, 'freight_awb_filename': 'awb.pdf'})
        shipment.write({'freight_stage': 'in_transit'})
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_cargo_that_only_flies_has_no_bill_of_lading(self):
        air = self._shipment([(self.furniture, 5)], mode='air')
        self.assertEqual((air.freight_bol_status, air.freight_awb_status), ('na', 'pending'))
        ocean = self._shipment([(self.furniture, 5)], mode='ocean')
        self.assertEqual((ocean.freight_bol_status, ocean.freight_awb_status), ('pending', 'na'))

    def test_ocean_needs_the_bill_of_lading(self):
        shipment = self._picked_up('ocean')
        with self.assertRaisesRegex(UserError, r"Upload the Bill of Lading before the cargo is in transit\."):
            shipment.write({'freight_stage': 'in_transit'})
        shipment.write({'freight_bol_file': self.PDF, 'freight_bol_filename': 'bol.pdf'})
        shipment.write({'freight_stage': 'in_transit'})
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_road_needs_the_lorry_receipt(self):
        shipment = self._picked_up('ftl')
        with self.assertRaisesRegex(UserError, "Upload the Lorry Receipt"):
            shipment.write({'freight_stage': 'in_transit'})
        add_transport_doc(shipment)
        shipment.write({'freight_stage': 'in_transit'})

    def test_a_shipment_of_the_old_flow_is_not_held(self):
        shipment = self._picked_up('air')
        shipment.sudo().freight_legacy_flow = True
        shipment.write({'freight_stage': 'in_transit'})
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_each_leg_needs_the_document_of_its_own_mode(self):
        shipment = self._shipment([(self.furniture, 5)], mode='intermodal')
        shipment.freight_payment_option = 'delivery'
        Leg = self.env['freight.leg']
        road, air = Leg.create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': self.hub.id, 'planned_end': '2027-03-02 12:00:00'},
            {'picking_id': shipment.id, 'mode': 'air', 'dest_id': self.depot.id, 'planned_end': '2027-03-05 12:00:00'},
        ])
        self.assertEqual((shipment.freight_bol_status, shipment.freight_awb_status), ('pending', 'pending'))
        allow_booking(shipment)
        for leg in (road, air):
            leg.action_request_quotes()
            quote = leg.quote_ids.filtered(lambda q: q.partner_id == self.carrier)
            quote.freight_quote_amount = 500.0
            book_quote(quote)
        road.action_set_stage('confirmed')
        road.action_set_stage('picked_up')
        with self.assertRaisesRegex(UserError, r"Upload the Lorry Receipt before .* is in transit\."):
            road.action_set_stage('in_transit')
        shipment.write({'freight_awb_file': self.PDF, 'freight_awb_filename': 'awb.pdf'})
        with self.assertRaisesRegex(UserError, "Lorry Receipt"):
            road.action_set_stage('in_transit')  # the air waybill does not stand in for it
        shipment.write({'freight_bol_file': self.PDF, 'freight_bol_filename': 'lr.pdf'})
        road.action_set_stage('in_transit')
        road.action_set_stage('delivered')

        # the air leg needs the air waybill, not the lorry receipt
        shipment.write({'freight_awb_file': False, 'freight_awb_filename': False})
        air.action_set_stage('confirmed')
        air.action_set_stage('picked_up')
        with self.assertRaisesRegex(UserError, r"Upload the Air Waybill before .* is in transit\."):
            air.action_set_stage('in_transit')
        shipment.write({'freight_awb_file': self.PDF, 'freight_awb_filename': 'awb.pdf'})
        air.action_set_stage('in_transit')
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_the_carrier_is_asked_to_upload_it_on_the_portal(self):
        shipment = self._shipment([(self.furniture, 5)], mode='air')
        shipment.freight_payment_option = 'delivery'
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids.filtered(lambda q: q.partner_id == self.carrier)
        quote.freight_quote_amount = 900.0
        book_quote(quote)
        author = quote.partner_id
        shipment.write({'freight_customs_file': self.PDF, 'freight_customs_filename': 'declaration.pdf'})
        with patch.object(type(shipment), '_freight_outstanding_customer_docs', return_value=[]):
            for stage in ('confirmed', 'picked_up'):
                quote.freight_portal_set_stage(stage, author)
        self.assertEqual(quote._freight_portal_transport_kind(), 'awb')
        with self.assertRaisesRegex(UserError, r"Please upload the air waybill on this page first"):
            quote.freight_portal_set_stage('in_transit', author)
        self.assertEqual(shipment.freight_stage, 'picked_up')
        quote.freight_portal_upload('awb', 'awb.pdf', b'%PDF-1.4\n%Valid AWB\n', author)
        self.assertEqual(shipment.freight_awb_filename, 'awb.pdf')
        quote.freight_portal_set_stage('in_transit', author)
        self.assertEqual(shipment.freight_stage, 'in_transit')
