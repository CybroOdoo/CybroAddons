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
from .common import PharmaReturnsRecallCommon


class TestPharmaDeviation(PharmaReturnsRecallCommon):
    """Tests for pharma.deviation integration on recall and sales return."""

    def test_sales_return_deviation_release_restocks(self):
        """Closing a sales-return deviation with Release restocks returned goods."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        ret = delivery.sudo()._create_return()
        ret.sudo().write({
            'pharma_return_type': 'other',
            'pharma_return_reason': 'Excess order',
        })
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id,
                'picking_id': ret.id,
                'product_id': self.tablet.id,
                'product_uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id,
                'quantity': 6.0,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.button_validate()
        self.assertTrue(ret.pharma_deviation_id)
        self.close_deviation(ret.pharma_deviation_id, 'release')
        self.assertEqual(ret.pharma_qa_decision, 'restock')

