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
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged

from .common import FreightDgCase

PDF_BYTES = b'%PDF-1.4\n%a dangerous goods paper\n'
PDF = base64.b64encode(PDF_BYTES).decode()


@tagged('post_install', '-at_install')
class TestDgUploadFlow(HttpCase, FreightDgCase):
    """The whole round: reject a paper with a reason, send the customer a link, the customer uploads, the verifier
    approves, and the line can be approved. The browser is the customer's: public pages, no login."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.paint.write({'sds_attachment': PDF, 'sds_filename': 'paint.pdf'})
        cls.verifier = new_test_user(
            cls.env, 'dgu_verifier', groups='base.group_user,stock.group_stock_user,'
            'purchase.group_purchase_user,freight_management_system.group_freight_dg_manager')

    def _csrf(self, url):
        page = self.url_open(url)
        self.assertEqual(page.status_code, 200)
        return page, re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    def test_reject_link_upload_approve(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.paint, 300)])
        shipment.owner_id.email = 'customer@example.com'
        for kind in ('dgd', 'dgun'):
            Picking.freight_console_dg_doc_upload(shipment.id, kind, f'{kind}.pdf', PDF)
        line = shipment.move_ids
        papers = {p.kind: p for p in shipment._freight_dg_line_papers(line)}

        # 1. the verifier approves two papers and rejects the declaration, with a reason
        as_verifier = Picking.with_user(self.verifier)
        as_verifier.freight_console_dg_paper_approve(shipment.id, papers['dgun'].id)
        as_verifier.freight_console_dg_paper_approve(shipment.id, papers['sds'].id)
        as_verifier.freight_console_dg_paper_reject(
            shipment.id, papers['dgd'].id, "The declaration is not signed", True)
        self.assertEqual(papers['dgd'].state, 'rejected')
        with self.assertRaisesRegex(Exception, r"\(2 of 3 approved\)"):
            as_verifier.freight_console_dg_line_approve(shipment.id, line.id)

        # 2. the link: only the papers that are not approved, with the reason shown
        options = as_verifier.freight_console_dg_link_options(shipment.id)
        self.assertEqual([p['label'] for p in options['papers'] if p['checked']], ["Safety Data Sheet (SDS)"])
        created = as_verifier.freight_console_dg_link_create(
            shipment.id, [papers['dgd'].id], 'customer@example.com', "Please sign page 2", 7)
        url = created['url'].replace(self.base_url(), '')
        self.assertTrue(url.startswith('/upload/'))
        self.assertNotIn(shipment.name, url)
        as_verifier.freight_console_dg_link_send(shipment.id, created['id'], created['token'])
        mail = self.env['mail.mail'].search([('email_to', '=', 'customer@example.com')], limit=1)
        self.assertIn(created['token'], mail.body_html)

        # 3. the customer: no login, sees the reason and the cargo, no prices
        page, csrf = self._csrf(url)
        self.assertIn("The declaration is not signed", page.text)
        self.assertIn(shipment.name, page.text)
        self.assertIn("UN1263", page.text)
        self.assertNotIn("Internal", page.text)
        self.assertEqual(self.url_open(url).text.count('type="file"'), 1, "one card for the one paper asked for")

        # 4. a bad file is refused and nothing is stored
        bad = self.url_open(url + '/submit', data={'csrf_token': csrf},
                            files={f'file_{papers["dgd"].id}': ('declaration.pdf', b'MZ\x90 not a pdf')})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("Only PDF, JPG or PNG", bad.text)
        self.assertEqual(papers['dgd'].state, 'rejected')
        self.assertEqual(self.env['freight.dg.upload.link'].browse(created['id']).state, 'active')

        # 5. the right file
        good = self.url_open(url + '/submit', data={'csrf_token': csrf},
                             files={f'file_{papers["dgd"].id}': ('signed.pdf', PDF_BYTES + b'signed')})
        self.assertEqual(good.status_code, 200)
        self.assertIn("received your documents", good.text)
        self.assertEqual(papers['dgd'].state, 'uploaded', "back to Uploaded (to verify)")
        self.assertEqual(papers['dgd'].version_ids[:1].source, 'customer')
        self.assertEqual(len(papers['dgd'].version_ids), 2, "the first file and its reason stay as history")
        self.assertTrue(any("Uploaded by customer via link" in (m.body or '') for m in shipment.message_ids))
        self.assertIn(self.verifier, shipment.activity_ids.filtered(
            lambda a: a.summary == "Review the dangerous goods").user_id)
        self.assertEqual(self.env['freight.dg.upload.link'].browse(created['id']).state, 'used')
        self.assertIn("already sent", self.url_open(url).text)

        # 6. the verifier approves, and now the line can be approved
        as_verifier.freight_console_dg_paper_approve(shipment.id, papers['dgd'].id)
        as_verifier.freight_console_dg_line_approve(shipment.id, line.id)
        self.assertEqual(shipment.freight_dg_approval_status, 'approved')

    def test_expired_revoked_and_unknown_links(self):
        shipment = self._shipment([(self.paint, 300)])
        papers = shipment._freight_dg_line_papers(shipment.move_ids)
        Link = self.env['freight.dg.upload.link']
        link, token = Link._create_request(shipment, papers, '', '', 7)
        link.expires_at = fields.Datetime.now() - timedelta(minutes=1)
        link.invalidate_recordset()
        page = self.url_open(f'/upload/{token}')
        self.assertEqual(page.status_code, 200)
        self.assertIn("This link has expired", page.text)
        self.assertIn("Contact us", page.text)
        revoked, revoked_token = Link._create_request(shipment, papers, '', '', 7)
        revoked.action_revoke()
        self.assertIn("no longer valid", self.url_open(f'/upload/{revoked_token}').text)
        unknown = self.url_open('/upload/not-a-real-token')
        self.assertEqual(unknown.status_code, 404)
        self.assertIn("This link is not valid", unknown.text)
        # nothing was stored by any of them
        self.assertEqual(self.env['freight.dg.paper'].search_count([
            ('picking_id', '=', shipment.id), ('state', '=', 'uploaded')]), 1, "only the data sheet of the commodity")

    def test_the_public_endpoints_are_rate_limited(self):
        shipment = self._shipment([(self.paint, 300)])
        link, token = self.env['freight.dg.upload.link']._create_request(
            shipment, shipment._freight_dg_line_papers(shipment.move_ids), '', '', 7)
        with patch('odoo.addons.freight_management_system.controllers.dg_upload.PAGE_LIMIT', (2, 600)):
            statuses = [self.url_open(f'/upload/{token}').status_code for _i in range(4)]
        self.assertEqual(statuses[:2], [200, 200])
        self.assertEqual(statuses[2:], [429, 429])
        with patch('odoo.addons.freight_management_system.controllers.dg_upload.BAD_TOKEN_LIMIT', (2, 600)):
            guesses = [self.url_open(f'/upload/guess-{i}').status_code for i in range(4)]
        self.assertEqual(guesses[:2], [404, 404])
        self.assertEqual(guesses[2:], [429, 429])
