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
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .common import FreightDgCase

PDF = b'%PDF-1.4 test'


@tagged('post_install', '-at_install')
class TestDocsPage(FreightDgCase, HttpCase):
    """The customer uploads the required documents on a web page; a rejected one is e-mailed back with its reason."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer.email = 'buyer@example.com'
        cls.shipment = cls._shipment([(cls.furniture, 100)], mode='ocean')
        cls.link = cls.shipment._freight_docs_link()

    def _path(self, suffix=''):
        return '/freight' + self.link.split('/freight', 1)[1] + suffix

    def _csrf(self):
        html = self.url_open(self._path()).text
        return html.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

    def _upload(self, kind, name='ci.pdf', content=PDF):
        return self.url_open(self._path('/upload'), data={'kind': kind, 'csrf_token': self._csrf()},
                             files={'document': (name, content, 'application/pdf')})

    def test_page_lists_the_documents_to_upload(self):
        page = self.url_open(self._path())
        self.assertEqual(page.status_code, 200)
        self.assertIn('Commercial Invoice', page.text)
        self.assertIn('Packing List', page.text)
        self.assertIn('Waiting for your file', page.text)
        self.assertEqual(self.url_open('/freight/docs/%s/nope' % self.shipment.id).status_code, 404)

    def test_upload_stores_the_file_and_tells_the_salesperson(self):
        response = self._upload('ci')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.shipment.freight_ci_filename, 'ci.pdf')
        self.assertEqual(self.shipment.freight_ci_file.content, PDF)
        self.assertTrue(any('uploaded Commercial Invoice' in (m.body or '') for m in self.shipment.message_ids))
        self.assertIn('Received, we are checking it', self.url_open(self._path()).text)

    def test_papers_without_a_file_field_are_kept_as_attachments(self):
        """A certificate of origin has no field of its own: the upload must not crash, and the paper waits to be verified."""
        shipment = self.shipment
        kinds = ['ci', 'pl', 'coo', 'customs_import']
        with patch.object(type(shipment), '_freight_required_customer_kinds', return_value=kinds):
            self.assertEqual(self._upload('coo', name='coo.pdf').status_code, 200)
            attachment = self.env['ir.attachment'].search([
                ('res_model', '=', 'stock.picking'), ('res_id', '=', shipment.id),
                ('description', '=', 'freight_doc:coo')])
            self.assertEqual(attachment.name, 'coo.pdf')
            check = shipment.freight_customer_doc_check_ids.filtered(lambda c: c.kind == 'coo')
            self.assertEqual(check.state, 'pending')
            self.assertEqual(shipment._freight_checklist_doc_filename('coo'), 'coo.pdf')
            self._upload('coo', name='coo2.pdf')  # a new file replaces the first
            self.assertEqual(shipment._freight_checklist_doc_filename('coo'), 'coo2.pdf')
            self._upload('customs_import', name='boe.pdf')
            self.assertEqual(shipment.freight_import_customs_filename, 'boe.pdf')

    def test_the_air_waybill_has_its_own_file_field(self):
        shipment = self.shipment
        kinds = ['ci', 'pl', 'awb']
        with patch.object(type(shipment), '_freight_required_customer_kinds', return_value=kinds):
            self.assertEqual(self._upload('awb', name='awb.pdf').status_code, 200)
        self.assertEqual(shipment.freight_awb_filename, 'awb.pdf')
        self.assertTrue(shipment.freight_awb_file)

    def test_bad_files_are_refused(self):
        self._upload('ci', name='virus.exe', content=b'MZ')
        self.assertFalse(self.shipment.freight_ci_file)
        self._upload('ci', name='fake.pdf', content=b'not a pdf')
        self.assertFalse(self.shipment.freight_ci_file)
        self._upload('dgun', name='x.pdf')  # not a document this shipment needs
        self.assertFalse(self.shipment.freight_dgun_file)

    def test_rejection_emails_the_customer_with_the_reason_and_allows_a_new_upload(self):
        self._upload('ci')
        Picking = self.env['stock.picking']
        mails_before = self.env['mail.mail'].search_count([])
        Picking.freight_console_customer_doc_verify(self.shipment.id, 'ci', False, "The invoice is not signed")
        mail = self.env['mail.mail'].search([], order='id desc', limit=1)
        self.assertGreater(self.env['mail.mail'].search_count([]), mails_before)
        self.assertEqual(mail.recipient_ids, self.customer)
        self.assertIn('The invoice is not signed', mail.body_html)
        self.assertIn('/freight/docs/%s/' % self.shipment.id, mail.body_html)
        page = self.url_open(self._path()).text
        self.assertIn('Not accepted', page)
        self.assertIn('The invoice is not signed', page)
        # a corrected file puts it back to "to verify"
        self._upload('ci', name='ci2.pdf')
        self.assertEqual(self.shipment._freight_customer_docs()[0]['status'], 'pending')

    def test_an_accepted_document_cannot_be_replaced(self):
        self._upload('ci')
        self.env['stock.picking'].freight_console_customer_doc_verify(self.shipment.id, 'ci', True)
        self._upload('ci', name='other.pdf')
        self.assertEqual(self.shipment.freight_ci_filename, 'ci.pdf')

    def test_dangerous_goods_papers_and_declaration(self):
        shipment = self._shipment([(self.paint, 100)], mode='ocean')
        path = '/freight' + shipment._freight_docs_link().split('/freight', 1)[1]
        html = self.url_open(path).text
        self.assertIn('UN Packaging Certificate', html)
        self.assertIn('Dangerous goods declaration', html)
        csrf = html.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        self.url_open(path + '/upload', data={'kind': 'dgun', 'csrf_token': csrf},
                      files={'document': ('un.pdf', PDF, 'application/pdf')})
        self.assertEqual(shipment.freight_dgun_filename, 'un.pdf')
        self.url_open(path + '/declare', data={
            'signer': 'Ravi', 'cert': 'TC-9', 'cert_expiry': '2099-01-01', 'declaration_date': '2027-03-01',
            'csrf_token': csrf})
        self.assertEqual(shipment.freight_dg_signer, 'Ravi')
        self.assertEqual(shipment.freight_dg_declaration_status, 'done')
