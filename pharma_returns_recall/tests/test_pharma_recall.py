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


class TestPharmaRecall(PharmaReturnsRecallCommon):
    """Tests for pharma.recall and complaint_stock helpers."""

    def test_sequential_recall_does_not_double_subtract_prior_recovery(self):
        """R2: Quantities recovered in an earlier closed recall are subtracted once."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=50.0)
        recall1 = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Initial concern',
            'reason': 'First recall',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall1.with_user(self.qa_user).action_initiate()
        self.recover(recall1, qty=50.0)
        recall1.action_move_to_recalled_location()
        self.close_deviation(recall1.deviation_id, 'release')
        if recall1.state != 'closed':
            recall1.with_user(self.qa_user).action_close()
        self.assertEqual(recall1.state, 'closed')

        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=50.0)
        recall2 = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Follow-up concern',
            'reason': 'Second recall',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        cust_line = recall2.customer_ids.filtered(lambda c: c.partner_id == self.customer)
        self.assertEqual(cust_line.gross_delivered_qty, 100.0)
        self.assertEqual(cust_line.previously_recovered_qty, 50.0)
        self.assertEqual(cust_line.delivered_qty, 50.0)
        self.assertEqual(cust_line.acknowledgement_status, 'pending')

    def test_sequential_recall_counts_customer_return_once(self):
        """R2: goods a customer returned during an earlier closed recall are
        counted once (as that recall's recovery), not again as a return."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=50.0)
        recall1 = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Initial concern',
            'reason': 'First recall',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall1.with_user(self.qa_user).action_initiate()
        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 20.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo()._action_done()
        line1 = recall1.customer_ids.filtered(lambda c: c.partner_id == self.customer)
        self.assertEqual(line1.returned_qty, 20.0)
        self.recover(recall1, qty=50.0)
        recall1.action_move_to_recalled_location()
        self.close_deviation(recall1.deviation_id, 'release')
        if recall1.state != 'closed':
            recall1.with_user(self.qa_user).action_close_recall()
        self.assertEqual(recall1.state, 'closed')

        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=50.0)
        recall2 = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Follow-up concern',
            'reason': 'Second recall',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        cust_line = recall2.customer_ids.filtered(lambda c: c.partner_id == self.customer)
        self.assertEqual(cust_line.gross_delivered_qty, 100.0)
        self.assertEqual(cust_line.previously_recovered_qty, 50.0)
        self.assertEqual(cust_line.delivered_qty, 50.0)
        self.assertEqual(cust_line.acknowledgement_status, 'pending')

    def test_recall_recovered_qty_creates_delivery_return_picking(self):
        """Issue 1: Recovery receipts create real return pickings linked to deliveries."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Label defect',
            'reason': 'Return link check',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, qty=6.0)
        recall.customer_ids.unaccounted_explanation = 'Dispensed'
        recall.action_move_to_recalled_location()

        cust_line = recall.customer_ids[0]
        rec_pick = cust_line.recovery_picking_id
        self.assertEqual(rec_pick.state, 'done')
        recall.invalidate_recordset(['return_picking_ids'])
        self.assertTrue(rec_pick)
        self.assertEqual(rec_pick.location_dest_id, recall.location_dest_id)
        self.assertFalse(delivery.pharma_fully_returned)

    def test_cancel_and_release_restore_previous_lot_status(self):
        """Cancel / QA Release restores each batch's prior lot_status."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        self.released_lot.lot_status = 'on_hold'
        recall_cancel = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Hold check',
            'reason': 'Cancel restore check',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall_cancel.with_user(self.qa_user).action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        recall_cancel.with_user(self.qa_user).action_cancel()
        self.assertEqual(self.released_lot.lot_status, 'on_hold')

        quarantine_lot = self.released_lot.copy({'name': 'LOT-QUAR-RESTORE', 'lot_status': 'released'})
        self.create_outgoing_delivery(self.tablet, quarantine_lot, qty=5.0)
        quarantine_lot.lot_status = 'quarantine'
        recall_release = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quarantine check',
            'reason': 'Release restore check',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': quarantine_lot.id})],
        })
        recall_release.with_user(self.qa_user).action_initiate()
        self.assertEqual(quarantine_lot.lot_status, 'recalled')
        self.recover(recall_release, qty=5.0)
        recall_release.action_move_to_recalled_location()
        self.close_deviation(recall_release.deviation_id, 'release')
        self.assertEqual(quarantine_lot.lot_status, 'quarantine')

    def test_uom_conversion_in_customer_distribution(self):
        """R7: Customer distribution converts delivery & return UoMs to product UoM."""
        pack_uom = self.env['uom.uom'].create({
            'name': 'Pack of 10',
            'relative_factor': 10.0,
            'relative_uom_id': self.tablet.uom_id.id,
        })
        self.tablet_tmpl.uom_ids = [(4, pack_uom.id)]
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 20.0, lot_id=self.released_lot
        )
        picking = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [(0, 0, {
                'product_id': self.tablet.id,
                'product_uom_qty': 2.0,
                'product_uom': pack_uom.id,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': self.tablet.id,
                'product_uom_id': pack_uom.id,
                'lot_id': self.released_lot.id,
                'quantity': 2.0,
                'picked': True,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })
            move.picked = True
        picking._action_done()

        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'UoM check',
            'reason': 'Pack vs Unit',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        cust_line = recall.customer_ids.filtered(lambda c: c.partner_id == self.customer)
        self.assertEqual(cust_line.gross_delivered_qty, 20.0)
        self.assertEqual(cust_line.delivered_qty, 20.0)

    def test_non_qa_cannot_initiate_or_cancel_recall(self):
        """Only QA users can initiate or cancel a recall."""
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quality concern',
            'reason': 'Role check',
            'recall_class': 'class_2',
            'recover_stock': True,
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        with self.assertRaises(UserError):
            recall.with_user(self.role_user).action_initiate()
        with self.assertRaises(UserError):
            recall.with_user(self.role_user).action_cancel()

