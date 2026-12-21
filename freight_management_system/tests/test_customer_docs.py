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
import importlib.util
import os
from datetime import timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Date
from odoo.tests import TransactionCase, tagged
from odoo.tools import format_date

from .common import book_quote, move_to_stage

PDF_B64 = base64.b64encode(b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n').decode('ascii')
PNG_B64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='


@tagged('post_install', '-at_install')
class TestCustomerDocs(TransactionCase):
    """Required customer documents, validation, verification, and SO confirmation gates."""

    @classmethod
    def setUpClass(cls):
        """Set up partners, carrier, and normal/hazardous cargo products."""
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.carrier = Partner.create({'name': 'Doc Test Carrier', 'is_freight_carrier': True, 'is_company': True})
        cls.customer = Partner.create({'name': 'Doc Test Customer', 'is_company': True, 'country_id': cls.env.ref('base.us').id})
        cls.pickup = Partner.create({'name': 'US Origin', 'city': 'Chicago', 'country_id': cls.env.ref('base.us').id})
        cls.delivery_us = Partner.create({'name': 'US Dest', 'city': 'Dallas', 'country_id': cls.env.ref('base.us').id})
        cls.delivery_de = Partner.create({'name': 'DE Dest', 'city': 'Hamburg', 'country_id': cls.env.ref('base.de').id})
        cls.normal_prod = cls.env['product.product'].create({
            'name': 'Normal Boxes', 'type': 'consu', 'is_storable': False, 'weight': 10, 'volume': 0.1,
            'categ_id': cls.env.ref('freight_management_system.product_category_cargo_general').id,
        })
        # a line is dangerous when its commodity is in a hazardous category
        hazard_class = cls.env['freight.commodity.category'].create({'name': 'Doc Test Dangerous', 'is_hazardous': True})
        cls.haz_prod = cls.env['freight.commodity'].create({
            'name': 'Hazmat Drums', 'category_id': hazard_class.id, 'weight': 50, 'un_number': 'UN1993',
            'proper_shipping_name': 'Flammable liquid, n.o.s.', 'hazard_class': '3', 'packing_group': 'III',
        }).product_id

    def _make_shipment(self, mode='ftl', cross_border=False, hazardous=False):
        """Create a freight shipment with cargo for the given scenario."""
        Picking = self.env['stock.picking']
        cargo = {'product_id': (self.haz_prod if hazardous else self.normal_prod).id, 'qty': 1, 'weight': 10, 'volume': 0.1}
        if hazardous:
            cargo.update({'un_number': 'UN 1993', 'proper_shipping_name': 'FLAMMABLE LIQUID', 'hazard_class': '3'})
        ship_id = Picking.freight_console_save(False, {
            'customer_id': self.customer.id,
            'pickup_id': self.pickup.id,
            'delivery_id': (self.delivery_de if cross_border else self.delivery_us).id,
            'mode': mode,
            'cargo': [cargo],
        })
        return Picking.browse(ship_id)

    def test_options_sheet_and_email_list_the_required_documents(self):
        """The shipping options (sheet and e-mail) list the documents the customer has to send."""
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        labels = [d['label'] for d in shipment.freight_docs_data['docs']]
        self.assertIn("Commercial Invoice", labels)
        html = self.env['ir.actions.report']._render_qweb_html(
            'freight_management_system.report_freight_options', shipment.ids)[0].decode()
        self.assertIn("Required documents", html)
        self.assertIn("Commercial Invoice", html)
        self.assertIn("freight_docs_data", self.env.ref('freight_management_system.mail_template_freight_options').body_html)

    def test_required_kinds_per_cargo(self):
        """Verify required customer document kinds follow direction, mode, country, and hazard rules."""
        domestic = self._make_shipment(mode='ftl', cross_border=False, hazardous=False)
        self.assertEqual(domestic._freight_required_customer_kinds(), [])
        # customs follows the border, not the mode: an air shipment inside one country needs no customs papers
        air_domestic = self._make_shipment(mode='air', cross_border=False, hazardous=False)
        self.assertEqual(air_domestic._freight_required_customer_kinds(), [])
        air = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        air_kinds = air._freight_required_customer_kinds()
        self.assertEqual(air_kinds[:2], ['ci', 'pl'])
        haz_domestic = self._make_shipment(mode='ftl', cross_border=False, hazardous=True)
        self.assertEqual(haz_domestic._freight_required_customer_kinds(), ['dgd'])
        haz_ocean = self._make_shipment(mode='ocean', cross_border=True, hazardous=True)
        haz_kinds = haz_ocean._freight_required_customer_kinds()
        self.assertIn('ci', haz_kinds)
        self.assertIn('pl', haz_kinds)
        self.assertNotIn('bol', haz_kinds)  # the bill of lading is the carrier's, not asked from the customer
        self.assertIn('dgd', haz_kinds)

    def test_required_kinds_by_direction_mode_and_country(self):
        """Export, import, US ISF, EU ENS, and domestic India each produce the expected document list."""
        us = self.env.ref('base.us')
        de = self.env.ref('base.de')
        india = self.env.ref('base.in')
        company_country = self.env.company.country_id
        Partner = self.env['res.partner']

        us_partner = Partner.create({'name': 'US Partner DocTest', 'country_id': us.id})
        de_partner = Partner.create({'name': 'DE Partner DocTest', 'country_id': de.id})
        in_partner = Partner.create({'name': 'IN Partner DocTest', 'country_id': india.id})
        in_partner_2 = Partner.create({'name': 'IN Partner 2 DocTest', 'country_id': india.id})
        no_country_partner = Partner.create({'name': 'No Country DocTest'})

        # Export from company country -> US (we make the Shipping Bill ourselves)
        self.env.company.country_id = india
        export_sea = self._make_shipment(mode='ocean', cross_border=False)
        export_sea.write({'pickup_partner_id': in_partner.id, 'partner_id': us_partner.id})
        self.assertEqual(export_sea.freight_direction, 'export')
        self.assertEqual(export_sea._freight_required_customer_kinds(), ['ci', 'pl'])
        export_sea.freight_customs_by = 'broker'
        self.assertEqual(export_sea._freight_required_customer_kinds(), ['ci', 'pl'])
        # the customer's own broker files it: we need a copy of the Shipping Bill before loading
        export_sea.freight_customs_by = 'client'
        self.assertEqual(export_sea._freight_required_customer_kinds(), ['ci', 'pl', 'customs'])
        self.assertIn('customs', [row['kind'] for row in export_sea._freight_customer_docs()])

        # Road export => the lorry receipt (the Shipping Bill is ours)
        export_road = self._make_shipment(mode='ftl', cross_border=False)
        export_road.write({'pickup_partner_id': in_partner.id, 'partner_id': us_partner.id})
        self.assertEqual(export_road._freight_required_customer_kinds(), ['ci', 'pl', 'lr'])

        # Import into US by sea => ci, pl, isf (we file the Bill of Entry)
        self.env.company.country_id = us
        import_us_sea = self._make_shipment(mode='ocean', cross_border=False)
        import_us_sea.write({'pickup_partner_id': in_partner.id, 'partner_id': us_partner.id})
        self.assertEqual(import_us_sea.freight_direction, 'import')
        self.assertEqual(import_us_sea._freight_required_customer_kinds(), ['ci', 'pl', 'isf'])
        # the export side's setting does not matter for an import: only the import customs one
        import_us_sea.freight_customs_by = 'client'
        self.assertEqual(import_us_sea._freight_required_customer_kinds(), ['ci', 'pl', 'isf'])
        import_us_sea.freight_import_customs_by = 'client'
        self.assertEqual(import_us_sea._freight_required_customer_kinds(), ['ci', 'pl', 'customs_import', 'isf'])

        # Import into EU (DE) by air => ci, pl, ens
        self.env.company.country_id = de
        import_eu_air = self._make_shipment(mode='air', cross_border=False)
        import_eu_air.write({'pickup_partner_id': us_partner.id, 'partner_id': de_partner.id})
        self.assertEqual(import_eu_air.freight_direction, 'import')
        self.assertEqual(import_eu_air._freight_required_customer_kinds(), ['ci', 'pl', 'ens'])

        # Unknown country with direction set => default: ci, pl, transport document
        unknown_country = self._make_shipment(mode='air', cross_border=False)
        unknown_country.write({
            'pickup_partner_id': no_country_partner.id,
            'partner_id': de_partner.id,
            'freight_direction': 'import',
        })
        self.assertEqual(unknown_country._freight_required_customer_kinds(), ['ci', 'pl'])

        # Domestic India => exact old list: ti, ei, pl, ew, lr
        self.env.company.country_id = india
        in_domestic = self._make_shipment(mode='ftl', cross_border=False)
        in_domestic.write({'pickup_partner_id': in_partner.id, 'partner_id': in_partner_2.id})
        self.assertFalse(in_domestic.freight_direction)
        self.assertEqual(in_domestic._freight_required_customer_kinds(), ['ti', 'ei', 'pl', 'ew', 'lr'])

        self.env.company.country_id = company_country

    def test_upload_verify_reject_replace_and_blocking(self):
        """Verify upload, verify, mandatory rejection reason, reset on replace, and SO blocking."""
        Picking = self.env['stock.picking']
        shipment = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1200.0
        book_quote(quote)
        shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id

        # Cannot verify when no file is uploaded
        with self.assertRaises(UserError):
            Picking.freight_console_customer_doc_verify(shipment.id, 'ci', True)

        # Missing docs do not stop the order: the customer can accept first, the papers are due before the pickup
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        move_to_stage(shipment, 'confirmed')

        def pickup_blocked():
            with self.assertRaisesRegex(UserError, "before the pickup"):
                shipment.write({'freight_stage': 'picked_up'})
            self.assertEqual(shipment.freight_stage, 'confirmed')
        pickup_blocked()

        # Upload CI and PL -> pending ("To verify") still blocks the pickup until verified
        Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'invoice.pdf', PDF_B64)
        Picking.freight_console_customer_doc_upload(shipment.id, 'pl', 'packing.png', PNG_B64)
        payload = Picking.freight_console_read(shipment.id)
        statuses = {d['kind']: d['status'] for d in payload['customer_docs']}
        # the air waybill is the airline's and the Shipping Bill is ours: neither is asked from the customer
        self.assertEqual(statuses, {'ci': 'pending', 'pl': 'pending'})
        pickup_blocked()

        # Reject without reason raises UserError
        with self.assertRaises(UserError):
            Picking.freight_console_customer_doc_verify(shipment.id, 'ci', False, '   ')

        # Reject with reason sets rejected and blocks the pickup
        Picking.freight_console_customer_doc_verify(shipment.id, 'ci', False, 'Missing signature')
        payload = Picking.freight_console_read(shipment.id)
        ci_doc = next(d for d in payload['customer_docs'] if d['kind'] == 'ci')
        self.assertEqual(ci_doc['status'], 'rejected')
        self.assertEqual(ci_doc['reason'], 'Missing signature')
        self.assertTrue(ci_doc['reviewer'])
        pickup_blocked()

        # Replacing file (including via backend write) resets review to pending
        Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'invoice_v2.pdf', PDF_B64)
        ci_check = shipment.freight_customer_doc_check_ids.filtered(lambda c: c.kind == 'ci')
        self.assertEqual(ci_check.state, 'pending')
        self.assertFalse(ci_check.reason)

        # Verify CI & PL -> verified with reviewer and date, then the pickup is allowed
        Picking.freight_console_customer_doc_verify(shipment.id, 'ci', True)
        Picking.freight_console_customer_doc_verify(shipment.id, 'pl', True)
        self.assertEqual(ci_check.state, 'verified')
        self.assertTrue(ci_check.user_id)
        self.assertTrue(ci_check.date)
        shipment.write({'freight_stage': 'picked_up'})
        self.assertEqual(shipment.freight_stage, 'picked_up')

        # Backend file replacement also resets verified -> pending
        shipment.write({'freight_ci_file': PNG_B64, 'freight_ci_filename': 'invoice_scan.png'})
        self.assertEqual(ci_check.state, 'pending')

        # Removing a file resets the check record too
        shipment.write({'freight_ci_file': False, 'freight_ci_filename': False})
        self.assertEqual(shipment.freight_ci_check_state, 'not_uploaded')
        self.assertEqual(ci_check.state, 'pending')

    def test_form_buttons_banner_and_reject_wizard(self):
        """Verify form computed states, alert banner, Verify button, and reject wizard."""
        Picking = self.env['stock.picking']
        shipment = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        self.assertEqual(shipment.freight_ci_check_state, 'not_uploaded')
        self.assertIn('Commercial Invoice', shipment.freight_customer_docs_alert)

        Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'invoice.pdf', PDF_B64)
        Picking.freight_console_customer_doc_upload(shipment.id, 'pl', 'packing.png', PNG_B64)
        self.assertEqual(shipment.freight_ci_check_state, 'pending')
        self.assertEqual(shipment.freight_pl_check_state, 'pending')

        # Reject via form action -> wizard
        action = shipment.action_freight_reject_ci()
        self.assertEqual(action['res_model'], 'freight.document.reject.wizard')
        wizard = self.env['freight.document.reject.wizard'].with_context(action['context']).create({
            'reason': 'Blurry scan',
        })
        wizard.action_confirm()
        self.assertEqual(shipment.freight_ci_check_state, 'rejected')
        self.assertEqual(shipment.freight_ci_reject_reason, 'Blurry scan')

        # Verify via form buttons
        shipment.action_freight_verify_ci()
        shipment.action_freight_verify_pl()
        self.assertEqual(shipment.freight_ci_check_state, 'verified')
        self.assertEqual(shipment.freight_pl_check_state, 'verified')
        self.assertFalse(shipment.freight_ci_reject_reason)
        self.assertFalse(shipment.freight_customer_docs_alert)

    def test_docs_due_date_and_quotation_note_line(self):
        """Verify due date validation, send blocking without date, and quote note block."""
        Picking = self.env['stock.picking']
        shipment = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        book_quote(quote)
        shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id

        # Sending without freight_docs_due_date raises UserError
        with self.assertRaises(UserError):
            order.action_quotation_send()

        # Due date later than pickup date raises ValidationError
        pickup_day = shipment.scheduled_date.date()
        with self.assertRaises(ValidationError):
            Picking.freight_console_set_docs_due_date(shipment.id, Date.to_string(pickup_day + timedelta(days=2)))

        # Setting a valid due date adds the single "Documents required from you" note line
        due_day = pickup_day - timedelta(days=1)
        Picking.freight_console_set_docs_due_date(shipment.id, Date.to_string(due_day))
        self.assertEqual(len(order.order_line.filtered('freight_docs_note')), 1)
        expected_due = format_date(self.env, due_day, lang_code=order.partner_id.lang, date_format='d MMM y')
        self.assertEqual(order.freight_docs_data.get('due'), expected_due)
        self.assertEqual(
            [d['label'] for d in order.freight_docs_data.get('docs', [])],
            ['Commercial Invoice', 'Packing List'],
        )

        # Rendered quotation report includes heading, due date, and document names
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'sale.action_report_saleorder', [order.id],
        )
        html_text = html.decode('utf-8') if isinstance(html, bytes) else html
        self.assertIn('Required documents:', html_text)
        self.assertIn('Submitted before:', html_text)
        self.assertIn(expected_due, html_text)
        self.assertIn('Commercial Invoice', html_text)
        self.assertIn('Packing List', html_text)

        # Quotation email template renders the simple inline required documents list and due date
        mail_tpl = self.env.ref('sale.email_template_edi_sale')
        rendered_mail = mail_tpl._render_field('body_html', [order.id])[order.id]
        self.assertIn('Required documents:', rendered_mail)
        self.assertIn('Submitted before:', rendered_mail)
        self.assertIn(expected_due, rendered_mail)
        self.assertIn('Commercial Invoice', rendered_mail)
        self.assertIn('Packing List', rendered_mail)

        # Sending succeeds once due date is set
        action = order.action_quotation_send()
        self.assertEqual(action['res_model'], 'mail.compose.message')

        # Switching to domestic non-hazardous empties freight_docs_data and omits the report block
        # (the quotation locked the route: this is the approved edit)
        shipment.with_context(freight_route_edit_ok=True).write({'freight_mode': 'ftl', 'partner_id': self.delivery_us.id})
        self.assertFalse(order.freight_docs_data)
        html2, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'sale.action_report_saleorder', [order.id],
        )
        html2_text = html2.decode('utf-8') if isinstance(html2, bytes) else html2
        self.assertNotIn('Required documents:', html2_text)

    def test_post_migrate_removes_old_document_lines(self):
        """Verify 20.0.1.0.7 post-migrate deletes legacy document note lines on draft/sent orders."""
        shipment = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        book_quote(quote)
        shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id
        legacy_line = self.env['sale.order.line'].create({
            'order_id': order.id,
            'display_type': 'line_note',
            'name': 'Documents to submit by 3 Dec 2026: Commercial Invoice, Packing List',
            'sequence': 999,
        })
        self.assertIn(legacy_line, order.order_line)

        mig_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'migrations', '20.0.1.0.7', 'post-migrate.py',
        )
        spec = importlib.util.spec_from_file_location('post_migrate_107', mig_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.migrate(self.env.cr, '20.0.1.0.6')
        self.env.invalidate_all()
        self.assertFalse(order.order_line.filtered(lambda line: line.display_type == 'line_note' and not line.freight_docs_note))

    def test_spoofed_and_invalid_uploads_rejected(self):
        """Verify spoofed file headers, bad extensions, and empty files raise UserError."""
        Picking = self.env['stock.picking']
        shipment = self._make_shipment(mode='air', cross_border=True, hazardous=False)
        fake_pdf = base64.b64encode(b'NOT_A_PDF_HEADER').decode('ascii')
        with self.assertRaises(UserError):
            Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'spoof.pdf', fake_pdf)
        with self.assertRaises(UserError):
            Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'script.exe', PDF_B64)
        with self.assertRaises(UserError):
            Picking.freight_console_customer_doc_upload(shipment.id, 'ci', 'bad.png', 'not-valid-base64!!!')
