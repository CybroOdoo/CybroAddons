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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import math
from odoo import api, fields, models


class StockLot(models.Model):
    """Extends stock.lot with cold chain thermal integrity, cumulative excursion budget, and MKT."""
    _inherit = 'stock.lot'

    pharma_hold_line_ids = fields.One2many(
        comodel_name='pharma.cold.hold.line',
        inverse_name='lot_id',
        string='Cold Chain Hold Records',
    )
    pharma_excursion_count = fields.Integer(
        string='Excursion Count',
        compute='_compute_cold_chain_metrics',
        help='Total number of temperature excursions that affected this batch.',
    )
    pharma_cumulative_excursion_minutes = fields.Float(
        string='Cumulative Excursion Time (Mins)',
        compute='_compute_cold_chain_metrics',
        digits=(7, 1),
        help='Cumulative duration outside allowed temperature limits across all incidents.',
    )
    pharma_excursion_budget_minutes = fields.Integer(
        string='Lifetime Excursion Budget (Mins)',
        related='product_id.product_tmpl_id.pharma_excursion_budget_minutes',
        readonly=True,
    )
    pharma_budget_exceeded = fields.Boolean(
        string='Excursion Budget Exceeded',
        compute='_compute_cold_chain_metrics',
        help='True when cumulative excursion duration exceeds the allowable lifetime budget.',
    )
    pharma_cold_mkt = fields.Float(
        string='Cumulative MKT (°C)',
        compute='_compute_cold_chain_metrics',
        digits=(5, 2),
        help='Haynes Mean Kinetic Temperature computed from excursion exposures.',
    )

    @api.depends('pharma_hold_line_ids', 'pharma_hold_line_ids.excursion_id.state', 'pharma_hold_line_ids.excursion_id.duration_minutes')
    def _compute_cold_chain_metrics(self):
        for lot in self:
            excursions = lot.pharma_hold_line_ids.mapped('excursion_id')
            lot.pharma_excursion_count = len(excursions)
            cum_mins = sum(excursions.mapped('duration_minutes'))
            lot.pharma_cumulative_excursion_minutes = cum_mins
            budget = lot.pharma_excursion_budget_minutes or 120
            lot.pharma_budget_exceeded = bool(cum_mins > budget)

            # Calculate cumulative MKT across all excursion readings
            readings = excursions.mapped('reading_ids')
            temps = [r.value for r in readings if r.value is not False]
            if temps:
                lot.pharma_cold_mkt = lot._calculate_haynes_mkt(temps)
            else:
                lot.pharma_cold_mkt = 0.0

    @staticmethod
    def _calculate_haynes_mkt(temps):
        """Calculates Haynes Mean Kinetic Temperature for a list of temperatures in Celsius."""
        if not temps:
            return 0.0
        tk_list = [t + 273.15 for t in temps if (t + 273.15) > 0]
        if not tk_list:
            return 0.0
        dhr = 10000.0  # activation energy / gas constant (approx 83.144 kJ/mol / R)
        try:
            sum_exp = sum(math.exp(-dhr / tk) for tk in tk_list) / len(tk_list)
            if sum_exp <= 0:
                return 0.0
            mkt_k = dhr / (-math.log(sum_exp))
            return round(mkt_k - 273.15, 2)
        except (ValueError, ZeroDivisionError, OverflowError):
            return 0.0

    def action_view_cold_excursions(self):
        self.ensure_one()
        excursion_ids = self.pharma_hold_line_ids.mapped('excursion_id').ids
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_cold_excursion_action')
        action['domain'] = [('id', 'in', excursion_ids)]
        action['context'] = {'default_lot_id': self.id}
        return action

    def action_print_batch_cold_chain_report(self):
        self.ensure_one()
        return self.env.ref('pharma_cold_chain.action_report_cold_chain_batch').report_action(self)

