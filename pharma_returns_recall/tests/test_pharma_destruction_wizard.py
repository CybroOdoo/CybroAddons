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
import base64
from .common import PharmaReturnsRecallCommon


class TestPharmaDestructionWizard(PharmaReturnsRecallCommon):
    """Tests for pharma.destruction.wizard."""

    def test_destruction_wizard_destroys_disposed_recall_stock(self):
        """Destruction wizard moves disposed recall stock to inventory loss."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Packaging defect',
            'reason': 'Destruction wizard test',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, qty=6.0)
        recall.action_move_to_recalled_location()
        self.close_deviation(recall.deviation_id, 'reject')

        action = recall.with_user(self.qa_user).action_open_destruction_wizard()
        wizard = self.env['pharma.destruction.wizard'].browse(action['res_id'])
        wizard.with_user(self.qa_user).write({
            'destruction_method': 'autoclaving',
            'witness_id': self.qa_user.id,
            'certificate': base64.b64encode(b'cert-pdf').decode(),
            'certificate_filename': 'cert.pdf',
        })
        wizard.with_user(self.qa_user).action_confirm_destruction()
        self.assertTrue(recall.destroyed)
        self.assertEqual(recall.destruction_method, 'autoclaving')

