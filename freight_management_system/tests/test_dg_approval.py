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

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgApproval(FreightDgCase):
    """A Document Verifier approves every dangerous line before the shipment is quoted or booked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hauler = cls._carrier('Approval DG Hauler', dg_approved=True,
                                  dg_license_expiry=fields.Date.add(cls.today, days=200))
        # the paint has its safety data sheet; the solvent has none
        cls.paint.write({'sds_attachment': base64.b64encode(b'%PDF-1.4\n%sds\n').decode(), 'sds_filename': 'paint.pdf'})
        cls.verifier = new_test_user(
            cls.env, 'dga_verifier', groups='base.group_user,stock.group_stock_user,'
            'purchase.group_purchase_user,freight_management_system.group_freight_dg_manager')
        cls.salesman = new_test_user(
            cls.env, 'dga_sales', groups='base.group_user,sales_team.group_sale_salesman,stock.group_stock_user')

    def _approve_papers(self, shipment):
        """Every paper of the dangerous lines gets a file and is approved by the verifier (the line rule)."""
        pdf = base64.b64encode(b'%PDF-1.4\n%paper\n').decode()
        for line in shipment._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous'):
            for paper in shipment._freight_dg_line_papers(line):
                if not paper._file()[1]:
                    if paper.kind == 'sds':
                        line.write({'freight_sds_attachment': pdf, 'freight_sds_filename': 'sds.pdf'})
                    else:
                        shipment.write({f'freight_{paper.kind}_file': pdf, f'freight_{paper.kind}_filename': f'{paper.kind}.pdf'})
                if paper.state != 'approved':
                    paper.with_user(self.verifier).action_approve()

    def _approve(self, shipment):
        self._approve_papers(shipment)
        shipment.with_user(self.verifier).action_freight_dg_approve()

    def _price(self, shipment):
        self.env['stock.picking'].freight_console_add_quote(shipment.id, self.hauler.id, 1000)
        return shipment.freight_quote_ids.filtered(lambda q: q.partner_id == self.hauler)

    def test_normal_cargo_needs_no_approval(self):
        shipment = self._shipment([(self.furniture, 500)])
        self.assertEqual(shipment.freight_dg_approval_status, 'none')
        self.assertEqual(set(shipment.move_ids.mapped('freight_dg_state')), {'not_required'})
        self._price(shipment).action_freight_select()
        self.assertTrue(shipment.freight_fully_selected)
        shipment.action_freight_create_customer_quote()
        shipment.action_freight_customer_accepted()  # the customer accepts: the selected carrier is booked
        self.assertTrue(shipment.freight_fully_booked)

    def test_dangerous_lines_start_in_review_and_block_booking(self):
        shipment = self._shipment([(self.paint, 300)])
        self.assertEqual(shipment.freight_dg_approval_status, 'pending')
        self.assertEqual(shipment.move_ids.freight_dg_state, 'to_review')
        quote = self._price(shipment)
        with self.assertRaisesRegex(UserError, "Document Verifier"):
            quote.action_freight_book()
        with self.assertRaisesRegex(UserError, "Document Verifier"):
            shipment.action_freight_create_customer_quote()

    def test_approval_releases_the_shipment(self):
        shipment = self._shipment([(self.paint, 300)])
        quote = self._price(shipment)
        self._approve(shipment)
        self.assertEqual(shipment.freight_dg_approval_status, 'approved')
        quote.action_freight_select()
        self.assertTrue(shipment.freight_fully_selected)
        shipment.action_freight_create_customer_quote()
        self.assertTrue(shipment.freight_sale_id)

    def test_mixed_cargo_waits_only_for_its_dangerous_part(self):
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300)])
        self.assertEqual(shipment.freight_dg_approval_status, 'pending')
        states = {m.freight_commodity_id: m.freight_dg_state for m in shipment.move_ids}
        self.assertEqual(states[self.furniture], 'not_required')
        self.assertEqual(states[self.paint], 'to_review')
        with self.assertRaises(UserError) as caught:
            shipment._freight_dg_check_approved("book")
        self.assertIn("DG Test Paint", str(caught.exception))
        self.assertNotIn("DG Test Furniture", str(caught.exception))

    def test_only_a_verifier_reviews(self):
        shipment = self._shipment([(self.paint, 300)])
        with self.assertRaises(AccessError):
            shipment.with_user(self.salesman).action_freight_dg_approve()
        with self.assertRaises(AccessError):
            shipment.move_ids.with_user(self.salesman).write({'freight_dg_state': 'approved'})
        with self.assertRaises(AccessError):
            shipment.move_ids.write({'freight_dg_state': 'approved'})
        self.assertEqual(shipment.move_ids.freight_dg_state, 'to_review')

    def test_a_rejection_needs_a_reason_blocks_and_unlocks_the_cargo(self):
        shipment = self._shipment([(self.paint, 300)])
        shipment._freight_lock_cargo()
        self.assertTrue(shipment.freight_cargo_locked)
        with self.assertRaises(UserError):
            shipment.move_ids.with_user(self.verifier).action_freight_dg_reject("  ")
        shipment.move_ids.with_user(self.verifier).action_freight_dg_reject("UN number does not match the SDS")
        self.assertEqual(shipment.freight_dg_approval_status, 'rejected')
        self.assertEqual(shipment.move_ids.freight_dg_review_note, "UN number does not match the SDS")
        self.assertFalse(shipment.freight_cargo_locked, "the salesperson can correct the cargo")
        with self.assertRaisesRegex(UserError, "Document Verifier"):
            self._price(shipment).action_freight_book()

    def test_changing_an_approved_line_sends_it_back_to_review(self):
        shipment = self._shipment([(self.paint, 300)])
        self._approve(shipment)
        move = shipment.move_ids
        move.write({'freight_un_number': move.freight_un_number})  # nothing changes
        self.assertEqual(move.freight_dg_state, 'approved')
        move.write({'freight_packing_group': 'I'})
        self.assertEqual(move.freight_dg_state, 'to_review')
        self.assertEqual(shipment.freight_dg_approval_status, 'pending')

    def test_a_rejected_line_that_is_corrected_returns_to_review(self):
        shipment = self._shipment([(self.paint, 300)])
        shipment.move_ids.with_user(self.verifier).action_freight_dg_reject("the hazard class is wrong")
        shipment.move_ids.write({'freight_hazard_class': '8'})
        self.assertEqual(shipment.move_ids.freight_dg_state, 'to_review')

    def test_a_line_made_dangerous_needs_review_and_a_normal_one_does_not(self):
        shipment = self._shipment([(self.furniture, 500)])
        move = shipment.move_ids
        move.write({'freight_cargo_type': 'dangerous', 'freight_un_number': 'UN1263',
                    'freight_proper_shipping_name': 'Paint', 'freight_hazard_class': '3'})
        self.assertEqual(move.freight_dg_state, 'to_review')
        move.write({'freight_cargo_type': 'normal'})
        self.assertEqual(move.freight_dg_state, 'not_required')
        self.assertEqual(shipment.freight_dg_approval_status, 'none')

    def test_the_verifiers_get_a_todo_until_everything_is_reviewed(self):
        shipment = self._shipment([(self.paint, 300)])
        todo = shipment.activity_ids.filtered(lambda a: a.summary == "Review the dangerous goods")
        self.assertIn(self.verifier, todo.user_id)
        self._approve(shipment)
        self.assertFalse(shipment.activity_ids.filtered(lambda a: a.summary == "Review the dangerous goods"))

    def test_the_stage_cannot_move_on_without_approval(self):
        shipment = self._shipment([(self.paint, 300)])
        with self.assertRaisesRegex(UserError, "Document Verifier"):
            shipment.action_freight_carrier_confirmed()

    def test_the_console_shows_the_review_and_its_queue(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.paint, 300)])
        data = Picking.with_user(self.verifier).freight_console_read(shipment.id)['dg_approval']
        self.assertEqual(data['status'], 'pending')
        self.assertTrue(data['can_review'])
        self.assertEqual([line['state'] for line in data['lines']], ['to_review'])
        self.assertFalse(Picking.with_user(self.salesman).freight_console_read(shipment.id)['dg_approval']['can_review'])
        home = Picking.with_user(self.verifier).freight_console_home()
        self.assertIn('dg_review', next(r['scopes'] for r in home['rows'] if r['id'] == shipment.id))
        self.assertEqual(home['counts']['dg_review'], sum('dg_review' in r['scopes'] for r in home['rows']))
        self.assertTrue(Picking.with_user(self.verifier).freight_console_bootstrap()['can_review_dg'])
        self._approve_papers(shipment)
        Picking.with_user(self.verifier).freight_console_dg_approve(shipment.id)
        self.assertEqual(Picking.freight_console_read(shipment.id)['dg_approval']['status'], 'approved')

    # ------------------------------------------------------------------
    # the papers of the dangerous goods
    # ------------------------------------------------------------------
    PDF = base64.b64encode(b'%PDF-1.4\n%dangerous goods\n').decode()

    def test_the_data_sheet_is_attached_to_a_dangerous_line(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.furniture, 500), (self.paint, 300)])
        paint = shipment.move_ids.filtered(lambda m: m.freight_cargo_type == 'dangerous')
        normal = shipment.move_ids - paint
        Picking.with_user(self.salesman).freight_console_dg_sds_upload(shipment.id, paint.id, 'paint_sds.pdf', self.PDF)
        self.assertEqual(paint.freight_sds_filename, 'paint_sds.pdf')
        sds = next(d for d in Picking.freight_console_read(shipment.id)['dg_approval']['docs'] if d['kind'] == 'sds')
        self.assertTrue(sds['has_file'])
        self.assertEqual(sds['filename'], 'paint_sds.pdf')
        with self.assertRaises(UserError):  # a normal line has no data sheet
            Picking.freight_console_dg_sds_upload(shipment.id, normal.id, 'x.pdf', self.PDF)
        with self.assertRaises(UserError):  # the same file rules as every upload
            Picking.freight_console_dg_sds_upload(shipment.id, paint.id, 'sds.exe', self.PDF)
        Picking.freight_console_dg_sds_upload(shipment.id, paint.id, False, False)
        self.assertFalse(paint.freight_sds_attachment)

    def test_the_packaging_papers_can_be_attached_before_the_pickup(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.paint, 300)])
        self.assertEqual(shipment.freight_stage, 'draft')
        data = Picking.freight_console_read(shipment.id)
        self.assertTrue(data['documents']['dgun']['can_upload'], "not held back until the pickup")
        docs = {d['kind']: d for d in data['dg_approval']['docs']}
        self.assertEqual(set(docs), {'dgd', 'dgun', 'sds'}, "container packing is only for the sea")
        self.assertFalse(any(d['has_file'] for k, d in docs.items() if k != 'sds'))
        for kind in ('dgd', 'dgun'):
            Picking.with_user(self.salesman).freight_console_dg_doc_upload(shipment.id, kind, f'{kind}.pdf', self.PDF)
        docs = {d['kind']: d for d in Picking.freight_console_read(shipment.id)['dg_approval']['docs']}
        self.assertTrue(all(d['has_file'] for d in docs.values()))
        self.assertEqual(shipment.freight_dgun_status, 'done')
        self.assertEqual(shipment.freight_dgd_filename, 'dgd.pdf')
        with self.assertRaises(UserError):
            Picking.freight_console_dg_doc_upload(shipment.id, 'dgun', 'fake.pdf', base64.b64encode(b'not a pdf').decode())
        with self.assertRaises(UserError):
            Picking.freight_console_dg_doc_upload(shipment.id, 'bol', 'bol.pdf', self.PDF)
        Picking.freight_console_dg_doc_upload(shipment.id, 'dgun', False, False)
        self.assertEqual(shipment.freight_dgun_status, 'missing')

    def test_normal_cargo_has_no_dangerous_goods_papers(self):
        shipment = self._shipment([(self.furniture, 500)])
        data = self.env['stock.picking'].freight_console_read(shipment.id)
        self.assertEqual(data['dg_approval']['docs'], [])
        self.assertFalse(data['documents']['dgun']['can_upload'] and data['documents']['dgun']['status'] != 'na')

    # ------------------------------------------------------------------
    # no approval before every paper is approved
    # ------------------------------------------------------------------
    def test_a_line_needs_all_its_papers_approved(self):
        Picking = self.env['stock.picking']
        shipment = self._shipment([(self.solvent, 300)])  # no data sheet on the commodity
        line = shipment.move_ids
        self.assertFalse(line.freight_sds_attachment)
        with self.assertRaisesRegex(UserError, r"Approve all papers first \(0 of 2 approved\)"):
            shipment.with_user(self.verifier).action_freight_dg_approve()
        info = Picking.with_user(self.verifier).freight_console_read(shipment.id)['dg_approval']
        self.assertEqual(info['lines'][0]['hint'], "Approve all papers first (0 of 2 approved)")
        self.assertFalse(info['lines'][0]['can_approve'])
        self.assertEqual(info['text'], "0 of 1 line approved · 0 of 2 papers approved")
        Picking.freight_console_dg_sds_upload(shipment.id, line.id, 'solvent_sds.pdf', self.PDF)
        Picking.freight_console_dg_doc_upload(shipment.id, 'dgd', 'dgd.pdf', self.PDF)
        papers = shipment._freight_dg_line_papers(line)
        self.assertEqual(set(papers.mapped('state')), {'uploaded'}, "uploaded papers wait for the verifier")
        papers[0].with_user(self.verifier).action_approve()
        with self.assertRaisesRegex(UserError, r"\(1 of 2 approved\)"):
            shipment.with_user(self.verifier).action_freight_dg_approve()
        papers[1].with_user(self.verifier).action_approve()
        shipment.with_user(self.verifier).action_freight_dg_approve()
        self.assertEqual(line.freight_dg_state, 'approved')
        info = Picking.freight_console_read(shipment.id)['dg_approval']
        self.assertEqual(info['text'], "1 of 1 line approved · 2 of 2 papers approved")

    def test_a_shipment_is_approved_all_or_nothing(self):
        shipment = self._shipment([(self.paint, 300), (self.solvent, 100)])
        self._approve_papers(shipment)
        solvent = shipment.move_ids.filtered(lambda m: m.freight_commodity_id == self.solvent)
        shipment._freight_dg_line_papers(solvent).filtered(lambda p: p.kind == 'sds').with_user(self.verifier).action_undo()
        with self.assertRaisesRegex(UserError, "Approve all papers first"):
            shipment.with_user(self.verifier).action_freight_dg_approve()
        self.assertEqual(set(shipment.move_ids.mapped('freight_dg_state')), {'to_review'},
                         "the paint is not approved on its own")

    def test_a_rejection_does_not_need_the_data_sheet(self):
        shipment = self._shipment([(self.solvent, 300)])
        shipment.move_ids.with_user(self.verifier).action_freight_dg_reject("no data sheet was sent at all")
        self.assertEqual(shipment.freight_dg_approval_status, 'rejected')

    def test_the_reject_form_opens_without_a_reason(self):
        shipment = self._shipment([(self.paint, 300)])
        action = shipment.with_user(self.verifier).action_freight_dg_reject_form()
        self.assertEqual(action['res_model'], 'freight.dg.reject.wizard')
        wizard = self.env['freight.dg.reject.wizard'].with_user(self.verifier).with_context(
            **action['context']).create({'note': "UN number does not match the SDS"})
        wizard.action_reject()
        self.assertEqual(shipment.freight_dg_approval_status, 'rejected')
