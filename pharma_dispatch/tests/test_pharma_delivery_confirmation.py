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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.exceptions import AccessError
from odoo.tests import tagged
from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestPharmaDeliveryConfirmation(PharmaDispatchCommon):
    """Tests for auto-created read-only pharma.delivery.confirmation records."""

    def test_mark_delivered_creates_delivery_confirmation(self):
        """Marking a shipment delivered auto-creates a confirmation per picking."""
        shipment = self._dispatched()
        picking = shipment.picking_ids[:1]
        att = self.env['ir.attachment'].create({
            'name': 'pod_receipt.pdf',
            'raw': b'%PDF-1.4\n',
        })
        shipment.write({
            'received_by': 'Nurse Sarah Connor',
            'receiver_signature': self.SIGNATURE,
            'pod_attachment_ids': [(6, 0, [att.id])],
            'receipt_note': 'Received at main pharmacy counter',
        })
        shipment.action_mark_delivered()

        self.assertEqual(picking.delivery_confirmation_count, 1)
        confirmation = picking.delivery_confirmation_ids
        self.assertEqual(confirmation.shipment_id, shipment)
        self.assertEqual(confirmation.receiver_name, 'Nurse Sarah Connor')
        self.assertEqual(confirmation.arrived_intact, 'yes')
        self.assertEqual(confirmation.receipt_note, 'Received at main pharmacy counter')
        self.assertEqual(confirmation.confirmed_by_id, self.env.user)
        self.assertEqual(confirmation.attachment_ids, att)
        self.assertTrue(confirmation.line_ids)

    def test_delivery_confirmation_is_read_only_for_users(self):
        """Users cannot manually create or update delivery confirmations."""
        shipment = self._dispatched()
        picking = shipment.picking_ids[:1]
        shipment.write({
            'received_by': 'John Doe',
            'receiver_signature': self.SIGNATURE,
        })
        shipment.action_mark_delivered()
        confirmation = picking.delivery_confirmation_ids

        with self.assertRaises(AccessError):
            self.env['pharma.delivery.confirmation'].with_user(self.operator).create({
                'picking_id': picking.id,
                'receiver_name': 'Unauthorized',
            })
        with self.assertRaises(AccessError):
            confirmation.with_user(self.operator).write({
                'receiver_name': 'Edited',
            })
