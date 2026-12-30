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


class TestPharmaComplaint(PharmaReturnsRecallCommon):
    """Tests for pharma.complaint (review/close gates and severity recall reuse)."""

    def test_complaint_requires_review_and_blocks_close_with_open_recall(self):
        """R6: Reply/Close blocked from New; Close blocked while linked recall is open."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        complaint = self.env['pharma.complaint'].create({
            'picking_id': delivery.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'classification': 'major',
            'description': 'Damaged seal',
            'reply_text': 'Investigating',
            'closure_justification': 'Attempted early close',
        })
        with self.assertRaises(UserError):
            complaint.action_send_reply()
        with self.assertRaises(UserError):
            complaint.action_close()

        complaint.action_investigate()
        self.assertEqual(complaint.state, 'in_review')
        self.assertTrue(complaint.recall_id)
        with self.assertRaises(UserError):
            complaint.action_close()

        complaint.recall_id.with_user(self.qa_user).action_cancel()
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')

    def test_multiple_major_critical_complaints_reuse_open_recall(self):
        """Issue 3: Second complaint on the same lot attaches to the existing open recall."""
        delivery1 = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        delivery2 = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        c1 = self.env['pharma.complaint'].create({
            'picking_id': delivery1.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'classification': 'major',
            'description': 'First complaint',
        })
        c1.action_investigate()
        self.assertEqual(c1.recall_id.recall_class, 'class_2')

        c2 = self.env['pharma.complaint'].create({
            'picking_id': delivery2.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'classification': 'critical',
            'description': 'Second critical complaint',
        })
        c2.action_investigate()
        self.assertEqual(c2.recall_id, c1.recall_id)
        self.assertEqual(c1.recall_id.recall_class, 'class_1')

