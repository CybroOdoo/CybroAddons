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

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import FreightDgCase, allow_booking, move_to_stage


@tagged('post_install', '-at_install')
class TestCustomsOnlyAcrossBorders(FreightDgCase):
    """Customs is for cargo that crosses the company's border: export when it leaves, import when it enters."""

    def _route(self, from_country, to_country, mode='ocean'):
        shipment = self._shipment([(self.furniture, 5)], mode=mode)
        shipment.pickup_partner_id.country_id = from_country
        shipment.partner_id.country_id = to_country
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required',
                                       'freight_import_customs_required'])
        return shipment

    def test_customs_follows_the_border_not_the_mode(self):
        india, germany, france = self.env.ref('base.in'), self.env.ref('base.de'), self.env.ref('base.fr')
        export = self._route(india, germany)
        self.assertEqual((export.freight_export_customs_required, export.freight_import_customs_required), (True, False))
        imported = self._route(germany, india)
        self.assertEqual((imported.freight_export_customs_required, imported.freight_import_customs_required),
                         (False, True))
        for domestic in (self._route(india, india), self._route(india, india, mode='air')):
            self.assertFalse(domestic.freight_customs_required)
        transit = self._route(germany, france)  # neither leaves nor enters the company's country
        self.assertEqual((transit.freight_export_customs_required, transit.freight_import_customs_required),
                         (False, False))

    def test_same_country_has_no_clearance_surcharge_or_customs_fields(self):
        india, germany = self.env.ref('base.in'), self.env.ref('base.de')
        shipment = self._route(india, germany)
        shipment.write({'freight_customs_by': 'own', 'freight_customs_fee': 150.0})
        self.assertTrue(shipment.freight_surcharge_ids.filtered(lambda s: s.source == 'customs'))
        shipment.partner_id.country_id = india
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required'])
        shipment._freight_sync_customs_surcharge()
        self.assertFalse(shipment.freight_surcharge_ids.filtered(lambda s: s.source == 'customs'),
                         "no clearance charge inside one country")
        form = self.env['stock.picking'].get_view(
            self.env.ref('freight_management_system.view_freight_shipment_form').id, 'form')['arch']
        self.assertIn('name="freight_customs_by" invisible="not freight_export_customs_required"', form)
        self.assertIn('name="freight_import_customs_by" invisible="not freight_import_customs_required"', form)

    def test_import_has_its_own_surcharge(self):
        shipment = self._route(self.env.ref('base.de'), self.env.ref('base.in'))
        shipment.write({'freight_import_customs_by': 'own', 'freight_import_customs_fee': 90.0})
        line = shipment.freight_surcharge_ids.filtered(lambda s: s.source == 'customs_import')
        self.assertEqual(line.amount, 90.0)
        self.assertFalse(shipment.freight_surcharge_ids.filtered(lambda s: s.source == 'customs'))


@tagged('post_install', '-at_install')
class TestCustomsBlocksDispatch(FreightDgCase):
    """Export clearance is needed before the cargo is in transit, import clearance before it is delivered."""

    PDF = base64.b64encode(b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n').decode()

    def _international(self, mode='ocean', imported=False):
        shipment = self._shipment([(self.furniture, 5)], mode=mode)
        india, germany = self.env.ref('base.in'), self.env.ref('base.de')
        shipment.pickup_partner_id.country_id = germany if imported else india
        shipment.partner_id.country_id = india if imported else germany
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required',
                                       'freight_import_customs_required'])
        shipment.freight_payment_option = 'delivery'  # no prepayment in the way
        return shipment

    def test_export_declaration_blocks_in_transit_but_not_pickup(self):
        shipment = self._international()
        self.assertTrue(shipment.freight_export_customs_required)
        self.assertIn("upload the customs declaration", shipment._freight_customs_blocker())
        move_to_stage(shipment, 'picked_up')  # the cargo may be collected without the papers
        self.assertEqual(shipment.freight_stage, 'picked_up')
        with self.assertRaisesRegex(UserError, "customs declaration"):
            shipment.write({'freight_stage': 'in_transit'})
        shipment.write({'freight_customs_file': self.PDF, 'freight_customs_filename': 'shipping-bill.pdf'})
        shipment.write({'freight_stage': 'in_transit'})
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_import_declaration_blocks_out_for_delivery_and_delivery(self):
        shipment = self._international(imported=True)
        self.assertTrue(shipment.freight_import_customs_required)
        self.assertFalse(shipment.freight_export_customs_required)
        self.assertIn("bill of entry", shipment._freight_customs_blocker('import'))
        move_to_stage(shipment, 'in_transit')  # no export papers are asked for an import
        for stage in ('out_for_delivery', 'delivered'):
            with self.assertRaisesRegex(UserError, "bill of entry"):
                shipment.write({'freight_stage': stage})
        shipment.write({'freight_import_customs_file': self.PDF, 'freight_import_customs_filename': 'entry.pdf'})
        shipment.write({'freight_stage': 'out_for_delivery'})
        self.assertEqual(shipment.freight_stage, 'out_for_delivery')

    def test_import_declaration_is_also_needed_when_out_for_delivery_is_skipped(self):
        shipment = self._international(imported=True)
        move_to_stage(shipment, 'in_transit')
        with self.assertRaisesRegex(UserError, "bill of entry"):
            shipment.write({'freight_stage': 'delivered'})
        shipment.write({'freight_import_customs_file': self.PDF, 'freight_import_customs_filename': 'entry.pdf'})
        shipment.write({'freight_stage': 'delivered'})
        self.assertEqual(shipment.freight_stage, 'delivered')

    def test_earlier_stages_are_not_held_back(self):
        shipment = self._international()
        move_to_stage(shipment, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'picked_up')

    def test_customer_clearing_it_needs_their_copy_verified(self):
        """Their own broker clears it, but we want their copy of the declaration, checked, before the cargo moves."""
        for imported in (False, True):
            side = 'import' if imported else 'export'
            kind = 'customs_import' if imported else 'customs'
            file_field = 'freight_import_customs' if imported else 'freight_customs'
            shipment = self._international(imported=imported)
            shipment.write({'freight_customs_by': 'client', 'freight_import_customs_by': 'client'})
            self.assertIn("copy", shipment._freight_customs_blocker(side))
            move_to_stage(shipment, 'picked_up')
            # the customer's copy is asked for on their documents list and reviewed like any other paper
            self.assertIn(kind, shipment._freight_required_customer_kinds())
            shipment.write({f'{file_field}_file': self.PDF, f'{file_field}_filename': 'copy.pdf'})
            row = next(r for r in shipment._freight_customer_docs() if r['kind'] == kind)
            self.assertEqual(row['status'], 'pending', "a customer's copy is not verified by itself")
            self.assertIn("Verify the customer's copy", shipment._freight_customs_blocker(side))
            self.env['stock.picking'].freight_console_customer_doc_verify(shipment.id, kind, True)
            self.assertFalse(shipment._freight_customs_blocker(side))
            stage = 'delivered' if imported else 'in_transit'
            move_to_stage(shipment, 'in_transit')
            if imported:
                shipment.write({'freight_stage': stage})
            self.assertEqual(shipment.freight_stage, stage)

    def test_we_clearing_it_does_not_ask_the_customer_for_the_shipping_bill(self):
        shipment = self._international()
        for by in ('own', 'broker'):
            shipment.freight_customs_by = by
            self.assertNotIn('customs', shipment._freight_required_customer_kinds())
        shipment.freight_customs_by = 'client'
        self.assertIn('customs', shipment._freight_required_customer_kinds())

    def test_an_import_follows_the_import_customs_side(self):
        shipment = self._international(imported=True)
        shipment.freight_customs_by = 'client'  # the export side does not matter for an import
        self.assertNotIn('customs_import', shipment._freight_required_customer_kinds())
        shipment.freight_import_customs_by = 'client'
        self.assertIn('customs_import', shipment._freight_required_customer_kinds())

    def test_a_carrier_report_is_not_held_back_by_our_paperwork(self):
        shipment = self._international()
        move_to_stage(shipment, 'picked_up')
        shipment.with_context(freight_carrier_report=True).write({'freight_stage': 'in_transit'})
        self.assertEqual(shipment.freight_stage, 'in_transit')

    def test_domestic_shipment_is_not_blocked(self):
        india = self.env.ref('base.in')
        shipment = self._shipment([(self.furniture, 5)], mode='ftl')
        shipment.pickup_partner_id.country_id = india
        shipment.partner_id.country_id = india
        shipment.invalidate_recordset(['freight_customs_required', 'freight_export_customs_required',
                                       'freight_import_customs_required'])
        self.assertFalse(shipment._freight_customs_blocker())
        self.assertFalse(shipment._freight_customs_blocker('import'))

    def test_broker_clearance_needs_a_broker(self):
        shipment = self._international()
        shipment.write({'freight_customs_file': self.PDF, 'freight_customs_filename': 'declaration.pdf',
                        'freight_customs_by': 'broker'})
        self.assertIn("choose the customs broker", shipment._freight_customs_blocker())
        move_to_stage(shipment, 'picked_up')
        with self.assertRaisesRegex(UserError, "customs broker"):
            shipment.write({'freight_stage': 'in_transit'})
        shipment.freight_broker_id = self.env['res.partner'].create({'name': 'CHA Test'})
        self.assertFalse(shipment._freight_customs_blocker())

    def test_customs_declaration_file_is_checked(self):
        shipment = self._international()
        fake = base64.b64encode(b'NOT A PDF').decode()
        with self.assertRaises(UserError):
            shipment.write({'freight_customs_file': fake, 'freight_customs_filename': 'declaration.pdf'})
        with self.assertRaises(UserError):
            shipment.write({'freight_customs_file': self.PDF, 'freight_customs_filename': 'declaration.exe'})
        with self.assertRaises(UserError):
            shipment.write({'freight_import_customs_file': fake, 'freight_import_customs_filename': 'entry.pdf'})
        with self.assertRaises(UserError):
            self.env['stock.picking'].freight_console_upload(shipment.id, 'customs', 'declaration.pdf', fake)
        self.env['stock.picking'].freight_console_upload(shipment.id, 'customs', 'declaration.pdf', self.PDF)
        self.assertTrue(shipment.freight_customs_file)
        self.env['stock.picking'].freight_console_upload(shipment.id, 'customs_import', 'entry.pdf', self.PDF)
        self.assertTrue(shipment.freight_import_customs_file)
