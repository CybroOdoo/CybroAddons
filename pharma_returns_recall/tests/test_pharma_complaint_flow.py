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
from datetime import date, timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from ..models.complaint_stock import internal_write
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaComplaintFlow(PharmaReturnsRecallCommon):
    """Complaint onchanges, constraints, ADR alerts and the review/reply/close flow."""

    @classmethod
    def setUpClass(cls):
        """Add a second product and an undelivered lot of the tablet."""
        super().setUpClass()
        cls.capsule = cls.env['product.product'].create({
            'name': 'Test Amoxicillin 250mg',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
        })
        cls.capsule_lot = cls.env['stock.lot'].create({
            'name': 'LOT-CAP-001',
            'product_id': cls.capsule.id,
            'company_id': cls.company.id,
            'lot_status': 'released',
        })
        cls.other_tablet_lot = cls.env['stock.lot'].create({
            'name': 'LOT-REL-002',
            'product_id': cls.tablet.id,
            'company_id': cls.company.id,
            'lot_status': 'released',
            'expiry_date': date.today() + timedelta(days=365),
        })

    def _complaint(self, delivery=None, **vals):
        """Create a complaint on ``delivery`` (default: a new 5-unit delivery)."""
        delivery = delivery or self.create_outgoing_delivery(
            self.tablet, self.released_lot, qty=5.0)
        values = {
            'picking_id': delivery.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'classification': 'minor',
            'description': 'Cracked tablets',
        }
        values.update(vals)
        return self.env['pharma.complaint'].create(values)

    def _disposed_recall(self, lot, qty=6.0):
        """Deliver ``lot``, recall it and close the recall with Reject."""
        delivery = self.create_outgoing_delivery(self.tablet, lot, qty=qty)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Contamination',
            'reason': 'Disposed recall',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, qty=qty)
        recall.action_move_to_recalled_location()
        self.close_deviation(recall.deviation_id, 'reject')
        return delivery, recall

    def test_01_onchange_picking_fills_customer_product_and_lot(self):
        """Selecting a single-line delivery fills customer, product and lot."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        complaint = self.env['pharma.complaint'].new({'picking_id': delivery.id})
        self.assertIsNone(complaint._onchange_picking_id())
        self.assertEqual(complaint.partner_id, self.customer)
        self.assertEqual(complaint.product_id, self.tablet)
        self.assertEqual(complaint.lot_id, self.released_lot)
        self.assertEqual(complaint.allowed_product_ids._origin, self.tablet)
        self.assertEqual(complaint.allowed_lot_ids._origin, self.released_lot)
        empty = self.env['pharma.complaint'].new({})
        self.assertIsNone(empty._onchange_picking_id())
        self.assertFalse(empty.allowed_product_ids)

    def test_02_onchange_product_clears_foreign_lot(self):
        """Changing the product drops a lot of another product."""
        complaint = self.env['pharma.complaint'].new({
            'product_id': self.capsule.id,
            'lot_id': self.released_lot.id,
        })
        complaint._onchange_product_id()
        self.assertFalse(complaint.lot_id)
        self.assertIsNone(complaint._onchange_lot_id_recalled())

    def test_03_received_date_cannot_be_in_future(self):
        """A complaint received tomorrow is rejected."""
        with self.assertRaises(ValidationError):
            self._complaint(received_date=date.today() + timedelta(days=1))

    def test_04_lot_must_belong_to_product(self):
        """A lot of another product is rejected."""
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': self.customer.id,
                'product_id': self.capsule.id,
                'lot_id': self.released_lot.id,
                'description': 'Mismatch',
            })

    def test_05_delivery_consistency_checks(self):
        """Customer, product and lot must match a done outgoing delivery."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        other_partner = self.env['res.partner'].create({'name': 'Other Pharmacy'})
        with self.assertRaises(ValidationError):
            self._complaint(delivery, partner_id=other_partner.id)
        with self.assertRaises(ValidationError):
            self._complaint(delivery, product_id=self.capsule.id, lot_id=self.capsule_lot.id)
        with self.assertRaises(ValidationError):
            self._complaint(delivery, lot_id=self.other_tablet_lot.id)
        draft = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
        })
        with self.assertRaises(ValidationError):
            self._complaint(draft)

    def test_06_response_deadline_follows_severity(self):
        """The deadline is the received date plus the company days of the severity."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=9.0)
        self.company.write({
            'pharma_complaint_critical_days': 2,
            'pharma_complaint_major_days': 5,
            'pharma_complaint_minor_days': 20,
        })
        today = date.today()
        for classification, days in (('critical', 2), ('major', 5), ('minor', 20)):
            complaint = self._complaint(delivery, classification=classification)
            self.assertEqual(complaint.response_deadline, today + timedelta(days=days))

    def test_07_adr_complaint_alerts_pharmacovigilance(self):
        """An ADR complaint schedules an activity for the PV officer, on create and on write."""
        self.company.pharma_pv_user_id = self.qa_user
        complaint = self._complaint(is_adr=True)
        self.assertEqual(complaint.activity_ids.user_id, self.qa_user)
        other = self._complaint()
        self.assertFalse(other.activity_ids)
        other.is_adr = True
        self.assertEqual(other.activity_ids.user_id, self.qa_user)

    def test_08_recall_link_is_workflow_only(self):
        """The recall of a complaint cannot be written by hand."""
        complaint = self._complaint()
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Manual', 'reason': 'Manual link',
        })
        with self.assertRaises(UserError):
            complaint.recall_id = recall
        self.assertFalse(complaint.recall_id)

    def test_09_minor_complaint_reply_and_close_gates(self):
        """Minor complaint: no recall, reply needs text, close needs justification."""
        complaint = self._complaint()
        complaint.action_investigate()
        self.assertEqual(complaint.state, 'in_review')
        self.assertFalse(complaint.recall_id)
        with self.assertRaises(UserError):
            complaint.action_investigate()
        with self.assertRaises(UserError):
            complaint.action_send_reply()
        with self.assertRaises(ValidationError):
            complaint.action_close()
        complaint.reply_text = 'Replacement stock shipped.'
        complaint.action_send_reply()
        self.assertEqual(complaint.state, 'reply_sent')
        self.assertEqual(complaint.reply_date, date.today())
        with self.assertRaises(ValidationError):
            complaint.action_close()
        complaint.closure_justification = 'Customer accepted the replacement.'
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')
        with self.assertRaises(UserError):
            complaint.action_close()
        with self.assertRaises(UserError):
            complaint.action_send_reply()

    def test_10_close_without_reply_records_the_reply_date(self):
        """Closing from In Review with a reply text dates the reply."""
        complaint = self._complaint(
            reply_text='Handled by phone.', closure_justification='Resolved by phone.')
        complaint.action_investigate()
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')
        self.assertEqual(complaint.reply_date, date.today())

    def test_11_view_recall_action(self):
        """A major complaint opens the recall it raised."""
        complaint = self._complaint(classification='major')
        complaint.action_investigate()
        action = complaint.action_view_recall()
        self.assertEqual(action['res_model'], 'pharma.recall')
        self.assertEqual(action['res_id'], complaint.recall_id.id)
        self.assertIn(complaint.name, complaint.recall_id.reason)

    def test_12_linked_complaint_adds_its_batch_to_draft_recall(self):
        """A complaint already linked to a draft recall adds its own batch to it."""
        first = self._complaint(classification='major')
        first.action_investigate()
        recall = first.recall_id
        delivery = self.create_outgoing_delivery(self.tablet, self.other_tablet_lot, qty=3.0)
        second = self._complaint(delivery, lot_id=self.other_tablet_lot.id, classification='major')
        with internal_write():
            second.recall_id = recall
        second._pharma_create_severity_recall()
        self.assertIn(self.other_tablet_lot, recall.batch_ids.lot_id)

    def test_13_recalled_delivery_cannot_get_a_complaint(self):
        """A delivery whose batch was recalled to disposal warns and blocks a complaint."""
        delivery, recall = self._disposed_recall(self.other_tablet_lot)
        self.assertEqual(recall.state, 'closed')
        self.assertTrue(delivery.pharma_in_recall)
        self.assertIn(delivery, self.env['stock.picking'].search(
            [('pharma_in_recall', '=', True)]))
        self.assertNotIn(delivery, self.env['stock.picking'].search(
            [('pharma_in_recall', '!=', True)]))
        complaint = self.env['pharma.complaint'].new({'picking_id': delivery.id})
        result = complaint._onchange_picking_id()
        self.assertIn('warning', result)
        self.assertFalse(complaint.picking_id)
        self.assertFalse(complaint.lot_id)
        with self.assertRaises(ValidationError):
            self._complaint(delivery, lot_id=self.other_tablet_lot.id)
