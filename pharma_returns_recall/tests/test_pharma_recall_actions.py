# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaRecallActions(PharmaReturnsRecallCommon):
    """Recall guards, genealogy search, close gates and smart-button actions."""

    def _recall(self, **vals):
        """Draft recall of the released lot (cause Other)."""
        values = {
            'cause': 'other',
            'other_cause': 'Label misprint',
            'reason': 'Recall action test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        }
        values.update(vals)
        return self.env['pharma.recall'].create(values)

    def test_01_other_cause_needs_a_description(self):
        """Cause Other without a description is rejected."""
        with self.assertRaises(ValidationError):
            self._recall(other_cause=False)

    def test_02_write_guards(self):
        """The verdict is set by the CoA check and the cause is fixed at initiation."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        recall = self._recall()
        with self.assertRaises(UserError):
            recall.retention_verdict = 'genuine'
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(recall.state, 'initiated')
        with self.assertRaises(UserError):
            recall.cause = 'manufacturing_defect'
        self.assertEqual(recall.cause, 'other')

    def test_03_genealogy_search_without_raw_materials(self):
        """The genealogy search needs batches and reports when none share raw materials."""
        empty = self._recall(batch_ids=False)
        with self.assertRaises(UserError):
            empty.action_suggest_related_batches()
        with self.assertRaises(UserError):
            empty._pharma_populate_customer_list()
        recall = self._recall()
        recall.action_suggest_related_batches()
        self.assertTrue(recall.suggested_batches_note)
        recall._pharma_populate_customer_list()
        self.assertFalse(recall.customer_ids)

    def test_04_close_and_destruction_gates(self):
        """Close needs QA Decision; destruction needs a closed rejected recall."""
        recall = self._recall()
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_close_recall()
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_open_destruction_wizard()
        self.assertFalse(recall.action_view_deviation())
        self.assertFalse(recall.action_view_withdrawal())

    def test_05_recovery_flow_actions(self):
        """Recovered stock moves to the recall location; the views list its transfers."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        recall = self._recall(recover_stock=True)
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, qty=6.0)
        recall.action_move_to_recalled_location()
        self.assertEqual(recall.state, 'qa_decision')
        with self.assertRaises(UserError):
            recall.recover_stock = False
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_close_recall()
        self.assertEqual(recall.mock_reconciled_percentage, 100.0)
        pickings = recall._pharma_stock_pickings()
        self.assertTrue(pickings)
        self.assertEqual(recall.recovery_picking_count, len(pickings))
        moves = recall.action_view_stock_moves()
        self.assertEqual(moves['domain'], [('picking_id', 'in', pickings.ids)])
        transfers = recall.action_view_recovery_pickings()
        self.assertEqual(transfers['res_model'], 'stock.picking')
        deviation = recall.action_view_deviation()
        self.assertEqual(deviation['res_id'], recall.deviation_id.id)
        self.assertEqual(recall.action_view_complaints()['domain'], [('recall_id', '=', recall.id)])
        self.close_deviation(recall.deviation_id, 'release')
        self.assertEqual(recall.state, 'closed')
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_open_destruction_wizard()
