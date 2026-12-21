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
import hashlib
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..models.freight_dg_upload import (
    MAX_PUBLIC_UPLOAD, FreightDgUploadLink, detect_type, validate_public_file)
from .common import FreightDgCase

PDF_BYTES = b'%PDF-1.4\n%a dangerous goods paper\n'
PDF = base64.b64encode(PDF_BYTES).decode()
PDF2 = base64.b64encode(b'%PDF-1.4\n%the corrected paper\n').decode()


@tagged('post_install', '-at_install')
class TestDgPapers(FreightDgCase):
    """Each paper of the dangerous goods is approved or rejected on its own; the line follows."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.paint.write({'sds_attachment': PDF, 'sds_filename': 'paint.pdf'})
        cls.verifier = new_test_user(
            cls.env, 'dgp_verifier', groups='base.group_user,stock.group_stock_user,'
            'purchase.group_purchase_user,freight_management_system.group_freight_dg_manager')
        cls.verifier2 = new_test_user(
            cls.env, 'dgp_verifier2', groups='base.group_user,stock.group_stock_user,'
            'freight_management_system.group_freight_dg_manager')
        cls.salesman = new_test_user(
            cls.env, 'dgp_sales', groups='base.group_user,sales_team.group_sale_salesman,stock.group_stock_user')

    def _ready(self):
        """A paint shipment whose papers (declaration, packaging certificate, data sheet) are all uploaded."""
        shipment = self._shipment([(self.paint, 300)])
        Picking = self.env['stock.picking']
        for kind in ('dgd', 'dgun'):
            Picking.freight_console_dg_doc_upload(shipment.id, kind, f'{kind}.pdf', PDF)
        line = shipment.move_ids
        papers = {p.kind: p for p in shipment._freight_dg_line_papers(line)}
        return shipment, line, papers

    # ---- the reason of a rejection
    def test_rejecting_a_paper_needs_a_reason(self):
        shipment, line, papers = self._ready()
        paper = papers['dgd'].with_user(self.verifier)
        for reason in ("", "   ", "too short", "x" * 1001):
            with self.assertRaises(UserError):
                paper.action_reject(reason)
        self.assertEqual(papers['dgd'].state, 'uploaded')
        paper.action_reject("The scan is illegible, please send it again")
        self.assertEqual(papers['dgd'].state, 'rejected')
        self.assertEqual(papers['dgd'].reason, "The scan is illegible, please send it again")
        self.assertEqual(papers['dgd'].decided_by_id, self.verifier)
        self.assertTrue(papers['dgd'].decided_date)
        self.assertEqual(papers['dgd'].version_ids.reason, "The scan is illegible, please send it again")
        self.assertEqual(shipment.freight_customer_doc_check_ids.filtered(lambda c: c.kind == 'dgd').state, 'rejected')
        paper.action_undo()
        paper.action_reject("x" * 1000)  # the longest reason there is
        self.assertEqual(len(papers['dgd'].reason), 1000)

    def test_rejecting_a_line_needs_a_reason(self):
        shipment, line, papers = self._ready()
        for reason in ("", "short", "y" * 1001):
            with self.assertRaises(UserError):
                line.with_user(self.verifier).action_freight_dg_reject(reason)
        self.assertEqual(line.freight_dg_state, 'to_review')
        line.with_user(self.verifier).action_freight_dg_reject("Wrong UN number for this product", request_upload=False)
        self.assertEqual(line.freight_dg_state, 'rejected')
        self.assertEqual(line.freight_dg_review_note, "Wrong UN number for this product")
        self.assertEqual(line.freight_dg_reviewed_by, self.verifier)
        self.assertFalse(line.freight_dg_request_upload)

    # ---- who decides
    def test_only_a_verifier_decides_on_the_server(self):
        shipment, line, papers = self._ready()
        for paper in papers.values():
            with self.assertRaises(AccessError):
                paper.with_user(self.salesman).action_approve()
            with self.assertRaises(AccessError):
                paper.with_user(self.salesman).action_reject("A good enough reason")
            with self.assertRaises(AccessError):
                paper.with_user(self.salesman).write({'state': 'approved'})
        with self.assertRaises(AccessError):
            line.with_user(self.salesman).action_freight_dg_approve()
        with self.assertRaises(AccessError):
            line.with_user(self.salesman).action_freight_dg_reject("A good enough reason")
        with self.assertRaises(AccessError):  # the same through the console's calls
            self.env['stock.picking'].with_user(self.salesman).freight_console_dg_paper_approve(shipment.id, papers['dgd'].id)
        self.assertEqual({p.state for p in papers.values()}, {'uploaded'})

    # ---- the line follows its papers
    def test_a_line_is_approved_only_when_all_its_papers_are(self):
        shipment, line, papers = self._ready()
        self.assertEqual(len(papers), 3)
        approvable = lambda: self.env['stock.picking'].with_user(self.verifier).freight_console_read(  # noqa: E731
            shipment.id)['dg_approval']['lines'][0]
        done = 0
        for paper in papers.values():
            info = approvable()
            self.assertFalse(info['can_approve'])
            self.assertEqual(info['hint'], f"Approve all papers first ({done} of 3 approved)")
            with self.assertRaisesRegex(UserError, f"Approve all papers first \\({done} of 3 approved\\)"):
                line.with_user(self.verifier).action_freight_dg_approve()
            paper.with_user(self.verifier).action_approve()
            done += 1
        self.assertTrue(approvable()['can_approve'])
        line.with_user(self.verifier).action_freight_dg_approve()
        self.assertEqual(shipment.freight_dg_approval_status, 'approved')

    def test_a_rejected_paper_blocks_the_line(self):
        shipment, line, papers = self._ready()
        for paper in papers.values():
            paper.with_user(self.verifier).action_approve()
        papers['dgun'].with_user(self.verifier).action_undo()
        papers['dgun'].with_user(self.verifier).action_reject("The certificate has expired")
        with self.assertRaisesRegex(UserError, r"\(2 of 3 approved\)"):
            line.with_user(self.verifier).action_freight_dg_approve()

    # ---- status reset and the history
    def test_a_new_file_resets_a_rejected_paper_and_keeps_the_history(self):
        shipment, line, papers = self._ready()
        paper = papers['dgd']
        paper.with_user(self.verifier).action_reject("The second page is missing")
        first = paper.version_ids
        self.env['stock.picking'].freight_console_dg_doc_upload(shipment.id, 'dgd', 'dgd_v2.pdf', PDF2)
        self.assertEqual(paper.state, 'uploaded', "back to Uploaded (to verify)")
        self.assertFalse(paper.reason)
        self.assertEqual(len(paper.version_ids), 2)
        self.assertEqual(first.state, 'rejected')
        self.assertEqual(first.reason, "The second page is missing")
        self.assertEqual(base64.b64decode(first.file), PDF_BYTES, "the earlier file is kept")
        self.assertEqual(paper.version_ids[:1].filename, 'dgd_v2.pdf')
        self.assertEqual(shipment.freight_customer_doc_check_ids.filtered(lambda c: c.kind == 'dgd').state, 'pending')
        data = self.env['stock.picking'].freight_console_read(shipment.id)['dg_approval']['docs']
        dgd = next(d for d in data if d['kind'] == 'dgd')
        self.assertEqual([v['state'] for v in dgd['versions']], ['uploaded', 'rejected'])

    def test_removing_a_file_makes_the_paper_missing_again(self):
        shipment, line, papers = self._ready()
        self.env['stock.picking'].freight_console_dg_doc_upload(shipment.id, 'dgun', False, False)
        self.assertEqual(papers['dgun'].state, 'missing')
        self.assertEqual(len(papers['dgun'].version_ids), 1, "the file sent is still in the history")

    def test_an_approved_paper_cannot_be_replaced(self):
        shipment, line, papers = self._ready()
        papers['dgd'].with_user(self.verifier).action_approve()
        with self.assertRaisesRegex(UserError, "approved"):
            self.env['stock.picking'].freight_console_dg_doc_upload(shipment.id, 'dgd', 'again.pdf', PDF2)
        with self.assertRaisesRegex(UserError, "approved"):
            self.env['stock.picking'].freight_console_dg_doc_upload(shipment.id, 'dgd', False, False)

    # ---- undo
    def test_undo_is_for_the_person_who_decided(self):
        shipment, line, papers = self._ready()
        paper = papers['dgd']
        paper.with_user(self.verifier).action_approve()
        with self.assertRaisesRegex(UserError, "who decided"):
            paper.with_user(self.verifier2).action_undo()
        self.assertTrue(self.env['stock.picking'].with_user(self.verifier).freight_console_read(
            shipment.id)['dg_approval']['docs'][0]['can_undo'])
        paper.with_user(self.verifier).action_undo()
        self.assertEqual(paper.state, 'uploaded')
        self.assertFalse(paper.decided_by_id)
        self.assertEqual(paper.version_ids.state, 'uploaded')
        paper.with_user(self.verifier).action_reject("Not the right document")
        paper.with_user(self.verifier).action_undo()
        self.assertEqual(paper.state, 'uploaded')

    def test_undoing_a_line_decision(self):
        shipment, line, papers = self._ready()
        line.with_user(self.verifier).action_freight_dg_reject("The packing group is wrong")
        with self.assertRaisesRegex(UserError, "who decided"):
            line.with_user(self.verifier2).action_freight_dg_undo()
        line.with_user(self.verifier).action_freight_dg_undo()
        self.assertEqual(line.freight_dg_state, 'to_review')
        for paper in papers.values():
            paper.with_user(self.verifier).action_approve()
        line.with_user(self.verifier).action_freight_dg_approve()
        with self.assertRaisesRegex(UserError, "Undo the approval"):
            papers['dgd'].with_user(self.verifier).action_undo()  # the line is approved on it
        line.with_user(self.verifier).action_freight_dg_undo()
        self.assertEqual(shipment.freight_dg_approval_status, 'pending')
        papers['dgd'].with_user(self.verifier).action_undo()

    # ---- the link
    def test_the_link_token_is_strong_hashed_and_free_of_ids(self):
        shipment, line, papers = self._ready()
        Link = self.env['freight.dg.upload.link']
        link, token = Link._create_request(shipment, papers['dgd'] | papers['dgun'], 'cust@example.com', "Hello", 7)
        self.assertGreaterEqual(len(token), 43, "at least 256 bits")
        self.assertNotEqual(link.sudo().token_hash, token)
        self.assertEqual(link.sudo().token_hash, hashlib.sha256(token.encode()).hexdigest())
        self.assertEqual(Link._from_token(token), link)
        self.assertFalse(Link._from_token(token + 'x'))
        self.assertFalse(Link._from_token(''))
        url = link._url(token)
        self.assertTrue(url.endswith(f'/upload/{token}'))
        self.assertNotIn(str(shipment.id) + '/', url)
        self.assertNotIn(shipment.name, url)
        self.assertEqual(link.expires_at.date(), (fields.Datetime.now() + timedelta(days=7)).date())
        other, other_token = Link._create_request(shipment, papers['dgd'], '', '', 3)
        self.assertNotEqual(token, other_token)
        self.assertEqual(other.expires_at.date(), (fields.Datetime.now() + timedelta(days=3)).date())
        self.assertEqual(link.paper_ids, papers['dgd'] | papers['dgun'])

    def test_a_link_expires_and_can_be_revoked(self):
        shipment, line, papers = self._ready()
        Link = self.env['freight.dg.upload.link']
        link, token = Link._create_request(shipment, papers['dgd'], 'cust@example.com', '', 14)
        self.assertEqual(link.state, 'active')
        link.expires_at = fields.Datetime.now() - timedelta(minutes=1)
        link.invalidate_recordset()
        self.assertEqual(link.state, 'expired')
        fresh, _token = Link._create_request(shipment, papers['dgd'], '', '', 7)
        fresh.action_revoke()
        self.assertEqual(fresh.state, 'revoked')
        self.assertTrue(fresh.revoked_by_id)
        with self.assertRaises(UserError):
            fresh._send_email(_token)

    def test_a_link_asks_for_real_papers_and_days(self):
        shipment, line, papers = self._ready()
        Link = self.env['freight.dg.upload.link']
        with self.assertRaises(UserError):
            Link._create_request(shipment, papers['dgd'], '', '', 5)
        with self.assertRaises(UserError):
            Link._create_request(shipment, papers['dgd'], 'not an email', '', 7)
        papers['dgd'].with_user(self.verifier).action_approve()
        with self.assertRaisesRegex(UserError, "at least one paper"):
            Link._create_request(shipment, papers['dgd'], '', '', 7)  # an approved paper is not asked for again

    def test_the_dialog_ticks_missing_and_rejected_papers(self):
        shipment = self._shipment([(self.solvent, 300)])  # nothing uploaded yet
        Picking = self.env['stock.picking']
        Picking.freight_console_dg_doc_upload(shipment.id, 'dgun', 'u.pdf', PDF)
        shipment._freight_dg_line_papers(shipment.move_ids).filtered(lambda p: p.kind == 'dgun').with_user(
            self.verifier).action_reject("The stamp cannot be read")
        options = Picking.with_user(self.verifier).freight_console_dg_link_options(shipment.id)
        self.assertEqual(options['default_days'], 7)
        self.assertEqual(options['days'], [3, 7, 14])
        self.assertEqual(options['email'], shipment.owner_id.email or '')
        by_label = {p['label'].split(' ·')[0]: p for p in options['papers']}
        self.assertTrue(by_label['Safety Data Sheet (SDS)']['checked'])  # missing
        self.assertTrue(by_label['UN Packaging Certificate']['checked'])  # rejected
        self.assertEqual(by_label['UN Packaging Certificate']['reason'], "The stamp cannot be read")

    # ---- the files
    def test_public_file_checks(self):
        png = b'\x89PNG\r\n\x1a\n' + b'0' * 20
        jpg = b'\xff\xd8\xff\xe0' + b'0' * 20
        self.assertEqual(validate_public_file('a.pdf', PDF_BYTES), 'pdf')
        self.assertEqual(validate_public_file('A.PNG', png), 'png')
        self.assertEqual(validate_public_file('a.jpeg', jpg), 'jpeg')
        self.assertEqual(validate_public_file('a.jpg', jpg), 'jpeg')
        for name, raw in (('virus.exe', b'MZ\x90\x00'), ('fake.pdf', b'not a pdf'), ('x.pdf', b''),
                          ('script.pdf', b'<script>alert(1)</script>'), ('page.html', b'<html></html>')):
            with self.assertRaises(UserError, msg=name):
                validate_public_file(name, raw)
        with self.assertRaisesRegex(UserError, "not what its name says"):
            validate_public_file('invoice.pdf', png)  # a PNG named .pdf
        with self.assertRaisesRegex(UserError, "not what its name says"):
            validate_public_file('exe_in_disguise', PDF_BYTES)
        validate_public_file('limit.pdf', b'%PDF-' + b'0' * (MAX_PUBLIC_UPLOAD - 5))  # exactly 20 MB
        with self.assertRaisesRegex(UserError, "too large"):
            validate_public_file('big.pdf', b'%PDF-' + b'0' * MAX_PUBLIC_UPLOAD)
        self.assertFalse(detect_type(b'GIF89a'))
        self.assertIsInstance(FreightDgUploadLink._hash('x'), str)

    def test_rate_limit_counts_requests(self):
        Hit = self.env['freight.upload.hit']
        self.assertTrue(all(Hit._allow('test:1.2.3.4', 3) for _i in range(3)))
        self.assertFalse(Hit._allow('test:1.2.3.4', 3))
        self.assertTrue(Hit._allow('test:5.6.7.8', 3), "another address has its own count")
