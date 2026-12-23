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
from odoo.exceptions import UserError
from .common import PharmaReturnsRecallCommon


class TestPharmaLotHold(PharmaReturnsRecallCommon):
    """A batch under investigation (critical complaint, reserve sample
    re-test) is On Hold, and gets its own status back when no recall
    follows."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # QA who also works in Inventory (reads lots, as in the real setup).
        cls.qa_stock_user = cls.env['res.users'].create({
            'name': 'Pharma QA Stock User',
            'login': 'pharma_qa_stock_user',
            'email': 'qa_stock@example.com',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('pharmaceutical_base.group_pharma_role_qa').id,
                cls.env.ref('stock.group_stock_user').id,
            ])],
        })

    def _complaint(self, classification, lot=None):
        lot = lot or self.released_lot
        delivery = self.create_outgoing_delivery(self.tablet, lot, qty=5.0)
        complaint = self.env['pharma.complaint'].create({
            'picking_id': delivery.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': lot.id,
            'classification': classification,
            'description': 'Tablets discoloured',
        })
        complaint.action_investigate()
        return complaint

    def _sample_and_coa(self, lot):
        self.tablet_tmpl.write({
            'retention_required': True,
            'retention_period_months': 12,
            'retention_location_id': self.retention_location.id,
        })
        lot.action_create_retention_sample()
        sample = lot.retention_sample_ids
        sample.retained_qty = 5.0
        sample.action_confirm()
        self.env['pharma.coa'].create({
            'lot_id': lot.id,
            'product_id': self.tablet_tmpl.id,
            'is_locked': True,
            'coa_line_ids': [(0, 0, {
                'parameter': 'Assay', 'expected_min': 95.0, 'expected_max': 105.0,
                'actual_value': 99.5, 'uom': '%', 'status': 'pass',
            })],
        })

    def _defect_recall(self, lots):
        return self.env['pharma.recall'].create({
            'reason': 'Suspected manufacturing defect',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': lot.id}) for lot in lots],
        })

    def _retest(self, recall, values):
        for lot, value in values.items():
            recall.retention_check_line_ids.filtered(
                lambda ln, lot=lot: ln.lot_id == lot
            ).with_user(self.qa_stock_user).retest_value = value

    # Critical complaint ---------------------------------------------------
    def test_critical_complaint_holds_the_batch(self):
        complaint = self._complaint('critical')
        self.assertEqual(self.released_lot.lot_status, 'on_hold')
        line = complaint.recall_id.batch_ids
        self.assertEqual(line.previous_lot_status, 'released')
        # No delivery of the held batch.
        with self.assertRaises(UserError):
            self.create_outgoing_delivery(self.tablet, self.released_lot, qty=1.0)

    def test_major_complaint_does_not_hold_the_batch(self):
        complaint = self._complaint('major')
        self.assertTrue(complaint.recall_id)
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_cancelled_recall_releases_the_complaint_hold(self):
        complaint = self._complaint('critical')
        complaint.recall_id.with_user(self.qa_user).action_cancel()
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_hold_restores_the_status_before_it(self):
        """An Approved batch goes back to Approved, not to Released."""
        lot = self.released_lot.copy({'name': 'LOT-APPR-1', 'lot_status': 'released'})
        complaint = self._complaint('critical', lot)
        lot.sudo().lot_status = 'approved'
        complaint.recall_id.batch_ids.sudo().previous_lot_status = 'approved'
        lot.sudo().lot_status = 'on_hold'
        complaint.recall_id.with_user(self.qa_user).action_cancel()
        self.assertEqual(lot.lot_status, 'approved')

    def test_deleted_draft_recall_releases_the_hold(self):
        complaint = self._complaint('critical')
        complaint.recall_id.unlink()
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_held_batch_can_still_record_its_reserve_sample(self):
        self._complaint('critical')
        self.assertTrue(self.released_lot._pharma_sample_allowed())
        self.assertTrue(self.released_lot.show_retain_sample)

    def test_qc_hold_is_not_a_sample_status(self):
        lot = self.released_lot.copy({'name': 'LOT-QC-HOLD', 'lot_status': 'on_hold'})
        self.assertFalse(lot._pharma_sample_allowed())

    def test_hold_kept_while_another_recall_holds_the_batch(self):
        first = self._complaint('critical')
        other = self._defect_recall(self.released_lot)
        other.batch_ids.sudo().previous_lot_status = 'released'
        first.recall_id.with_user(self.qa_user).action_cancel()
        self.assertEqual(self.released_lot.lot_status, 'on_hold')

    # Reserve sample re-test -----------------------------------------------
    def test_start_evaluation_holds_and_not_genuine_releases(self):
        self._sample_and_coa(self.released_lot)
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=4.0)
        recall = self._defect_recall(self.released_lot)
        self.assertEqual(self.released_lot.lot_status, 'released')
        recall.with_user(self.qa_stock_user).action_start_evaluation()
        self.assertEqual(self.released_lot.lot_status, 'on_hold')
        self._retest(recall, {self.released_lot: 100.0})
        recall.with_user(self.qa_stock_user).action_initiate()
        self.assertEqual(recall.state, 'not_required')
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_genuine_lot_recalled_not_genuine_lot_released(self):
        lot_a = self.released_lot
        lot_b = self.released_lot.copy({'name': 'LOT-HOLD-B', 'lot_status': 'released'})
        self._sample_and_coa(lot_a)
        self._sample_and_coa(lot_b)
        self.create_outgoing_delivery(self.tablet, lot_a, qty=4.0)
        self.create_outgoing_delivery(self.tablet, lot_b, qty=4.0)
        recall = self._defect_recall(lot_a | lot_b)
        recall.with_user(self.qa_stock_user).action_start_evaluation()
        self.assertEqual(set((lot_a | lot_b).mapped('lot_status')), {'on_hold'})
        self._retest(recall, {lot_a: 100.0, lot_b: 85.0})
        recall.with_user(self.qa_stock_user).action_initiate()
        self.assertEqual(lot_a.lot_status, 'released')
        self.assertEqual(lot_b.lot_status, 'recalled')
        # The status kept is the one before the hold.
        line_b = recall.batch_ids.filtered(lambda b: b.lot_id == lot_b)
        self.assertEqual(line_b.previous_lot_status, 'released')
        recall.with_user(self.qa_user).action_cancel()
        self.assertEqual(lot_b.lot_status, 'released')

    def test_cancel_under_evaluation_releases_the_hold(self):
        self._sample_and_coa(self.released_lot)
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=4.0)
        recall = self._defect_recall(self.released_lot)
        recall.with_user(self.qa_stock_user).action_start_evaluation()
        recall.with_user(self.qa_user).action_cancel()
        self.assertEqual(self.released_lot.lot_status, 'released')
