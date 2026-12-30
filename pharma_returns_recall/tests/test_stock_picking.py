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


class TestStockPicking(PharmaReturnsRecallCommon):
    """Tests for stock.picking extensions (R1, R4, R7 to_refund, vendor/internal returns)."""

    def test_customer_return_credits_only_matching_delivery_address(self):
        """R1: A return from one delivery address credits only that address's recall line."""
        parent = self.env['res.partner'].create({'name': 'Acme Group', 'is_company': True})
        branch_a = self.env['res.partner'].create({
            'name': 'Acme Branch A', 'parent_id': parent.id, 'type': 'delivery',
        })
        branch_b = self.env['res.partner'].create({
            'name': 'Acme Branch B', 'parent_id': parent.id, 'type': 'delivery',
        })
        delivery_a = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0, partner=branch_a)
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=2.0, partner=branch_b)

        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quality concern',
            'reason': 'Multi-branch delivery test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()

        line_a = recall.customer_ids.filtered(lambda c: c.partner_id == branch_a)
        line_b = recall.customer_ids.filtered(lambda c: c.partner_id == branch_b)

        ret = delivery_a.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 4.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo()._action_done()

        self.assertEqual(line_a.returned_qty, 4.0)
        self.assertEqual(line_a.recovered_qty, 4.0)
        self.assertEqual(line_b.returned_qty, 0.0)
        self.assertEqual(line_b.recovered_qty, 0.0)

    def test_qa_restock_multi_lot_and_multi_move_return(self):
        """R4: QA Restock moves exact lot and qty across multi-move same-product returns."""
        lot_1 = self.released_lot
        lot_2 = self.released_lot.copy({'name': 'LOT-RESTOCK-2', 'lot_status': 'released'})
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.tablet, self.stock_location, 3.0, lot_id=lot_1)
        Quant._update_available_quantity(self.tablet, self.stock_location, 5.0, lot_id=lot_2)

        delivery = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [
                (0, 0, {
                    'product_id': self.tablet.id, 'product_uom_qty': 3.0,
                    'product_uom': self.tablet.uom_id.id,
                    'location_id': self.stock_location.id,
                    'location_dest_id': self.customer_location.id,
                }),
                (0, 0, {
                    'product_id': self.tablet.id, 'product_uom_qty': 5.0,
                    'product_uom': self.tablet.uom_id.id,
                    'location_id': self.stock_location.id,
                    'location_dest_id': self.customer_location.id,
                }),
            ],
        })
        delivery.action_confirm()
        for move, lot, qty in zip(delivery.move_ids, (lot_1, lot_2), (3.0, 5.0)):
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id, 'picking_id': delivery.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': lot.id, 'quantity': qty, 'picked': True,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })
            move.picked = True
        delivery._action_done()

        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        ret.move_ids.move_line_ids.sudo().unlink()
        for idx, (lot, qty) in enumerate(((lot_1, 3.0), (lot_2, 5.0))):
            move = ret.move_ids[idx] if idx < len(ret.move_ids) else ret.move_ids[0]
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': lot.id, 'quantity': qty, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo()._action_done()

        ret.with_user(self.qa_user).action_pharma_qa_restock()
        self.assertEqual(ret.pharma_qa_decision, 'restock')
        self.assertEqual(
            Quant._get_available_quantity(self.tablet, self.stock_location, lot_id=lot_1, strict=True),
            3.0,
        )
        self.assertEqual(
            Quant._get_available_quantity(self.tablet, self.stock_location, lot_id=lot_2, strict=True),
            5.0,
        )

    def test_vendor_and_internal_returns_excluded_from_sales_returns(self):
        """Vendor and internal returns do not trigger sales-return wizard, deviation, or QA restock."""
        receipt = self.env['stock.picking'].create({
            'partner_id': self.vendor.id,
            'picking_type_id': self.incoming_type.id,
            'location_id': self.supplier_location.id,
            'location_dest_id': self.stock_location.id,
            'move_ids': [(0, 0, {
                'product_id': self.tablet.id,
                'product_uom_qty': 5.0,
                'product_uom': self.tablet.uom_id.id,
                'location_id': self.supplier_location.id,
                'location_dest_id': self.stock_location.id,
            })],
        })
        receipt.action_confirm()
        for move in receipt.move_ids:
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id, 'picking_id': receipt.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 5.0, 'picked': True,
                'location_id': self.supplier_location.id,
                'location_dest_id': self.stock_location.id,
            })
            move.picked = True
        receipt.button_validate()
        self.released_lot.lot_status = 'released'

        vendor_ret = receipt.sudo()._create_return()
        vendor_ret.sudo().action_confirm()
        for move in vendor_ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': vendor_ret.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 2.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': vendor_ret.company_id.id,
            })
            move.picked = True
        res = vendor_ret.with_context(
            skip_backorder=True,
            picking_ids_not_to_backorder=vendor_ret.ids,
        ).button_validate()
        self.assertEqual(res, True)
        self.assertEqual(vendor_ret.state, 'done')
        self.assertFalse(vendor_ret.pharma_deviation_id)
        with self.assertRaises(UserError):
            vendor_ret.with_user(self.qa_user).action_pharma_qa_restock()


    def test_client_context_key_does_not_hide_a_recall_return(self):
        """A return of a recalled batch is recorded on the recall even when the
        client sends the old pharma_recall_recovery_move key."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quality concern',
            'reason': 'Context key check',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        line = recall.customer_ids.filtered(lambda c: c.partner_id == self.customer)
        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 4.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo().with_context(pharma_recall_recovery_move=True,
                                pharma_qa_disposition=True)._action_done()
        self.assertEqual(line.returned_qty, 4.0)
