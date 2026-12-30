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
from odoo.exceptions import AccessError, ValidationError
from .common import PharmaReturnsRecallCommon


class TestPharmaRecallCustomer(PharmaReturnsRecallCommon):
    """Tests for pharma.recall.customer (constraints, ACL, and tracking)."""

    def test_customer_line_constraints_and_tracking(self):
        """Validate quantity/duplicate constraints and mail.thread tracking."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quality concern',
            'reason': 'Customer line checks',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        line = recall.customer_ids[0]
        line.action_mark_acknowledged()
        line.with_context(tracking_disable=False).write({'recovered_qty': 4.0})
        self.env.flush_all()
        self.env.cr.precommit.run()
        line.invalidate_recordset(['message_ids'])
        self.assertEqual(line.unaccounted_qty, 6.0)

        with self.assertRaises(ValidationError):
            line.recovered_qty = 11.0
        with self.assertRaises(ValidationError):
            line.recovered_qty = -1.0
        with self.assertRaises(ValidationError):
            self.env['pharma.recall.customer'].create({
                'recall_id': recall.id,
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 5.0,
            })

    def test_role_user_cannot_edit_batches_or_customers(self):
        """R7: group_pharma_role_user has read-only ACL on recall batches/customers."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'ACL test',
            'reason': 'ACL check',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        with self.assertRaises(AccessError):
            recall.batch_ids[0].with_user(self.role_user).unlink()
        with self.assertRaises(AccessError):
            recall.customer_ids[0].with_user(self.role_user).write({'recovered_qty': 1.0})

