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
from odoo.exceptions import UserError
from .common import PharmaReturnsRecallCommon


class TestPharmaRetentionCheckLine(PharmaReturnsRecallCommon):
    """Tests for pharma.retention.check.line and R3 multi-lot evaluation."""

    def _setup_sample_and_coa(self, lot):
        """Create a retention sample and CoA parameters for the given lot."""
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
                'parameter': 'Assay',
                'expected_min': 95.0,
                'expected_max': 105.0,
                'actual_value': 99.5,
                'uom': '%',
                'status': 'pass',
            })],
        })
        return sample

    def test_multi_lot_manufacturing_defect_tests_each_lot(self):
        """R3: Multi-lot manufacturing defect withdraws & evaluates each lot."""
        lot_a = self.released_lot
        lot_b = self.released_lot.copy({'name': 'LOT-R3-B', 'lot_status': 'released'})
        sample_a = self._setup_sample_and_coa(lot_a)
        sample_b = self._setup_sample_and_coa(lot_b)
        self.create_outgoing_delivery(self.tablet, lot_a, qty=4.0)
        self.create_outgoing_delivery(self.tablet, lot_b, qty=4.0)

        recall = self.env['pharma.recall'].create({
            'reason': 'Multi-lot defect check',
            'cause': 'manufacturing_defect',
            'batch_ids': [
                (0, 0, {'lot_id': lot_a.id}),
                (0, 0, {'lot_id': lot_b.id}),
            ],
        })
        qa_recall = recall.with_user(self.qa_user)
        qa_recall.action_start_evaluation()

        batch_a = recall.batch_ids.filtered(lambda b: b.lot_id == lot_a)
        batch_b = recall.batch_ids.filtered(lambda b: b.lot_id == lot_b)
        self.assertEqual(batch_a.withdrawal_id.sample_id, sample_a)
        self.assertEqual(batch_b.withdrawal_id.sample_id, sample_b)

        line_a = recall.retention_check_line_ids.filtered(lambda line: line.lot_id == lot_a)
        line_b = recall.retention_check_line_ids.filtered(lambda line: line.lot_id == lot_b)
        line_a.with_user(self.qa_user).retest_value = 100.0
        line_b.with_user(self.qa_user).retest_value = 85.0

        qa_recall.action_initiate()
        self.assertEqual(batch_a.retention_verdict, 'not_genuine')
        self.assertEqual(batch_b.retention_verdict, 'genuine')
        self.assertEqual(recall.retention_verdict, 'genuine')
        self.assertEqual(lot_a.lot_status, 'released')
        self.assertEqual(lot_b.lot_status, 'recalled')

        with self.assertRaises(UserError):
            line_a.with_user(self.qa_user).retest_value = 99.0

