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
from odoo import api, fields, models


class StockLot(models.Model):
    """Extends stock.lot with QA-controlled methods for Recalled and On Hold status."""
    _inherit = ['stock.lot', 'pharma.workflow.mixin']

    is_sold = fields.Boolean(
        string='Sold to Customer',
        compute='_compute_is_sold',
        search='_search_is_sold',
        help='True if this lot has been delivered to a customer.',
    )

    def _pharma_sample_allowed(self):
        """A released batch On Hold for a recall investigation can still have
        its reserve sample recorded, to be tested."""
        if super()._pharma_sample_allowed():
            return True
        return self.lot_status == 'on_hold' and bool(
            self.env['pharma.recall.batch'].sudo().search_count([
                ('lot_id', '=', self.id),
                ('previous_lot_status', '=', 'released'),
                ('recall_id.state', 'in', ('draft', 'under_evaluation')),
            ], limit=1))

    @api.model
    def _get_sold_lot_ids(self, lot_ids=None):
        """Return IDs of lots with net delivered quantity (deliveries minus returns) > 0."""
        MoveLine = self.env['stock.move.line']
        lot_filter = ('lot_id', 'in', lot_ids) if lot_ids is not None else ('lot_id', '!=', False)
        base = [lot_filter, ('state', '=', 'done')]
        delivered = MoveLine._read_group(
            domain=base + [
                ('location_dest_id.usage', '=', 'customer'),
                ('location_id.usage', '!=', 'customer'),
            ],
            groupby=['lot_id'],
            aggregates=['quantity:sum'],
        )
        returned = MoveLine._read_group(
            domain=base + [
                ('location_id.usage', '=', 'customer'),
                ('location_dest_id.usage', '!=', 'customer'),
            ],
            groupby=['lot_id'],
            aggregates=['quantity:sum'],
        )
        ret_by_lot = {lot.id: qty for lot, qty in returned if lot}
        return [
            lot.id for lot, qty in delivered
            if lot and (qty - ret_by_lot.get(lot.id, 0.0)) > 0.0
        ]

    @api.depends()
    def _compute_is_sold(self):
        """Determine whether each lot has a positive net delivered quantity."""
        if not self.ids:
            for rec in self:
                rec.is_sold = False
            return
        sold_lot_ids = set(self._get_sold_lot_ids(self.ids))
        for rec in self:
            rec.is_sold = rec.id in sold_lot_ids

    def _search_is_sold(self, operator, value):
        """Search lots by whether they have a positive net delivered quantity."""
        if operator not in ('=', '!='):
            raise NotImplementedError(self.env._("Unsupported operator for is_sold search."))
        sold_lot_ids = self._get_sold_lot_ids()
        want_sold = (operator == '=' and bool(value)) or (operator == '!=' and not bool(value))
        return [('id', 'in' if want_sold else 'not in', sold_lot_ids)]

    def action_recall_lot(self):
        """Set the lot status to Recalled.

        Only users with the QA role can execute a product batch recall.
        """
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can recall a lot / batch."),
        )
        self.write({'lot_status': 'recalled'})

    def action_hold_lot(self):
        """Set the lot status to On Hold.

        Only users with the QA role can place a lot / batch on hold.
        """
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can place a lot / batch on hold."),
        )
        self.write({'lot_status': 'on_hold'})

