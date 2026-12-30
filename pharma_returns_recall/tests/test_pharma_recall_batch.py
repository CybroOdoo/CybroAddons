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
from odoo.exceptions import ValidationError
from .common import PharmaReturnsRecallCommon


class TestPharmaRecallBatch(PharmaReturnsRecallCommon):
    """Tests for pharma.recall.batch."""

    def test_batch_quantities_and_unique_constraint(self):
        """Batch computes delivered qty net of returns and rejects duplicate lots."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=20.0)
        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id,
                'picking_id': ret.id,
                'product_id': self.tablet.id,
                'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id,
                'quantity': 4.0,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo()._action_done()

        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Quality concern',
            'reason': 'Batch qty check',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertEqual(recall.batch_ids[0].total_delivered_qty, 16.0)
        with self.assertRaises(ValidationError):
            recall.write({'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})]})

