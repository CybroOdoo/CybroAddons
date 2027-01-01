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

from .analytic_line import AGRI_COST_CATEGORIES


class StockMove(models.Model):
    """What the farm moves through stock: the value Odoo gives the move is the cost.

    The move says which crop cycle / batch it belongs to. Consumption moves charge their value to the analytic
    account of the cycle / batch (Odoo creates the analytic line from the value of the move)."""
    _inherit = 'stock.move'

    @api.depends('picking_id.name', 'is_inventory', 'inventory_name', 'origin', 'description_picking')
    def _compute_reference(self):
        """A farm move has no picking, but its analytic line needs a reference to be named after."""
        res = super()._compute_reference()
        for move in self:
            if not move.reference:
                move.reference = move.origin or move.description_picking or self.env._('Farm stock move')
        return res

    agri_analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Crop Cycle / Batch', copy=False, index='btree_not_null')
    agri_category = fields.Selection(AGRI_COST_CATEGORIES, string='Agriculture Category', copy=False)
    agri_charge_analytic = fields.Boolean(
        'Charge to Crop Cycle / Batch', copy=False,
        help='The value of the move is a cost of the crop cycle / batch (consumption). Receipts of produce are not.')

    # ------------------------------------------------------------ analytic
    def _get_analytic_distribution(self):
        if self.agri_charge_analytic and self.agri_analytic_account_id:
            return {str(self.agri_analytic_account_id.id): 100.0}
        return super()._get_analytic_distribution()

    def _prepare_analytic_line_values(self, account_field_values, amount, unit_amount):
        vals = super()._prepare_analytic_line_values(account_field_values, amount, unit_amount)
        if self.agri_category:
            vals['agri_category'] = self.agri_category
        if self.agri_activity_id:
            vals['agri_activity_id'] = self.agri_activity_id.id
        return vals

    def _create_analytic_move(self):
        """The cost of what the farm used up. With Projects installed (Timesheets brings it) Odoo only charges moves
        of an operation type that is set to do so; a farm move has none, and would silently cost nothing."""
        farm_moves = self.filtered(lambda move: move.agri_charge_analytic and move.agri_analytic_account_id)
        for move in farm_moves:
            values = move._prepare_analytic_lines()
            if values:
                move.analytic_account_line_ids += self.env['account.analytic.line'].sudo().create(values)
        return super(StockMove, self - farm_moves)._create_analytic_move()
