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
from odoo.tests import tagged
from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestPharmaDeliveryConfirmationLine(PharmaDispatchCommon):
    """Tests for auto-populated pharma.delivery.confirmation.line snapshots."""

    def test_confirmation_line_captures_discrepancy_quantities(self):
        """Line snapshot records shipped, accepted, damaged, and shortage quantities."""
        shipment = self._dispatched()
        delivery = shipment.delivery_ids[:1]
        s_line = delivery.line_ids[:1]
        shipped = s_line.quantity
        s_line.write({
            'damaged_qty': 1.0,
            'receipt_note': '1 damaged',
        })
        delivery.write({
            'arrival_damaged': True,
            'arrival_reason': 'Outer carton crushed',
        })
        shipment.write({
            'arrived_intact': 'no',
            'received_by': 'Pharmacist Alice',
            'receiver_signature': self.SIGNATURE,
        })
        shipment.action_mark_delivered()

        confirmation = delivery.picking_id.delivery_confirmation_ids
        self.assertEqual(confirmation.arrived_intact, 'no')
        self.assertEqual(confirmation.arrival_reason, 'Outer carton crushed')
        c_line = confirmation.line_ids[:1]
        self.assertEqual(c_line.shipped_qty, shipped)
        self.assertEqual(c_line.accepted_qty, shipped - 1.0)
