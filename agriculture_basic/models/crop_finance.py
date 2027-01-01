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


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    budget_ids = fields.One2many('agriculture.crop.budget', 'cycle_id')
    budget_count = fields.Integer(compute='_compute_budget_count')
    can_create_budget = fields.Boolean(compute='_compute_budget_count')
    account_move_count = fields.Integer(string='Bills and Invoices', compute='_compute_account_move_count')

    @api.depends('budget_ids', 'state')
    def _compute_budget_count(self):
        is_manager = self.env.user.has_group('agriculture_basic.group_agri_manager')
        for cycle in self:
            cycle.budget_count = len(cycle.budget_ids)
            cycle.can_create_budget = (
                is_manager and not cycle.budget_ids and cycle.state not in ('closed', 'cancelled'))

    def action_open_budget(self):
        """Open the budget of this cycle; it is made the first time."""
        self.ensure_one()
        budget = self.budget_ids[:1] or self.env['agriculture.crop.budget'].create({'cycle_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Crop Budget"),
            'res_model': 'agriculture.crop.budget',
            'res_id': budget.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------ bills and invoices of the cycle
    def _get_account_move_lines(self):
        """Lines of the bills and invoices charged to this cycle's analytic account."""
        self.ensure_one()
        AccountMoveLine = self.env['account.move.line'].sudo()
        if not self.analytic_account_id:
            return AccountMoveLine
        return AccountMoveLine.search([
            ('analytic_distribution', 'in', self.analytic_account_id.ids),
            ('display_type', '=', 'product'),
            ('move_id.move_type', 'in', self.env['account.move'].get_invoice_types(include_receipts=True)),
            ('parent_state', '!=', 'cancel'),
        ])

    @api.depends('analytic_account_id')
    def _compute_account_move_count(self):
        for cycle in self:
            cycle.account_move_count = len(cycle._get_account_move_lines().move_id)

    def action_view_account_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Bills and Invoices"),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._get_account_move_lines().move_id.ids)],
            'context': {'create': False},
        }

    # ------------------------------------------------------------------ #88 cost statement
    def _get_cost_statement_data(self):
        """The figures of the printed cost statement."""
        self.ensure_one()
        AnalyticLine = self.env['account.analytic.line'].sudo()
        labels = dict(AGRI_COST_CATEGORIES)
        costs = []
        if self.analytic_account_id:
            domain = (AnalyticLine._agri_account_domain(self.analytic_account_id)
                      + AnalyticLine._agri_side_domain())
            for category, amount, count in AnalyticLine._read_group(
                    domain, ['agri_category'], ['amount:sum', '__count']):
                costs.append({
                    'label': labels.get(category) or self.env._("Not categorised"),
                    'count': count,
                    'amount': -amount,
                    'share': -100.0 * amount / self.total_cost if self.total_cost else 0.0,
                })
        costs.sort(key=lambda cost: -cost['amount'])
        budget = self.budget_ids[:1]
        area, quantity = self.area, self.harvested_qty
        return {
            'costs': costs,
            'budget': budget,
            'planned_cost': budget.planned_cost if budget else self.planned_cost,
            'cost_per_acre': self.total_cost / area if area else 0.0,
            'revenue_per_acre': self.revenue / area if area else 0.0,
            'profit_per_acre': self.profit / area if area else 0.0,
            'cost_per_unit': self.total_cost / quantity if quantity else 0.0,
            'moves': self._get_cost_statement_moves(),
        }

    def _get_cost_statement_moves(self):
        """Posted bills and invoices with the amount, before tax, charged to this cycle."""
        if not self.env.user.has_group('account.group_account_readonly'):
            return []
        AnalyticLine = self.env['account.analytic.line']
        account_id = self.analytic_account_id.id
        lines = self._get_account_move_lines().filtered(lambda line: line.parent_state == 'posted')
        moves = []
        for move in lines.move_id.sorted(lambda m: (m.invoice_date or m.date, m.id)):
            charged = 0.0
            for line in lines.filtered(lambda move_line: move_line.move_id == move):
                percent = sum(share for account, share in AnalyticLine._agri_split_distribution(
                    line.analytic_distribution) if account == account_id)
                charged += line.balance * percent / 100.0
            moves.append({
                'name': move.name,
                'date': move.invoice_date or move.date,
                'type': dict(move._fields['move_type']._description_selection(self.env))[move.move_type],
                'partner': move.partner_id.name or '',
                'amount': charged if move.is_purchase_document(include_receipts=True) else -charged,
            })
        return moves


class AccountMove(models.Model):
    _inherit = 'account.move'

    agri_cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', copy=False, index='btree_not_null', check_company=True,
        domain="[('analytic_account_id', '!=', False), ('state', '!=', 'cancelled'), "
               "('company_id', '=', company_id)]",
        help="Charge this bill or invoice to a crop cycle. The lines without an analytic account are charged to "
             "the cycle, so the cost or the sale shows on it once the document is posted.")

    agri_unit_account_id = fields.Many2one(
        'account.analytic.account', string='Crop Cycle / Batch', compute='_compute_agri_unit_account', store=True,
        index='btree_not_null', help='The first crop cycle or livestock batch charged on the lines.')

    @api.depends('line_ids.agri_unit_account_id')
    def _compute_agri_unit_account(self):
        for move in self:
            move.agri_unit_account_id = move.line_ids.agri_unit_account_id[:1]

    @api.onchange('agri_cycle_id')
    def _onchange_agri_cycle_id(self):
        """Lines charged to the crop cycle chosen before follow the new choice."""
        for line in self._get_agri_lines().filtered('analytic_distribution'):
            account_ids = [
                account for account, _percent
                in self.env['account.analytic.line']._agri_split_distribution(line.analytic_distribution)]
            if len(account_ids) == 1 and self.env['agriculture.crop.cycle'].sudo().search_count(
                    [('analytic_account_id', '=', account_ids[0])], limit=1):
                line.analytic_distribution = False
        self._agri_charge_cycle()

    def _get_agri_lines(self):
        return self.invoice_line_ids.filtered(lambda line: line.display_type == 'product')

    def _agri_charge_cycle(self):
        """Charge the lines that have no analytic account to the crop cycle of the document."""
        for move in self.filtered(lambda m: m.agri_cycle_id and m.is_invoice(include_receipts=True)):
            # sudo: whoever posts the document may have no agriculture rights
            account = move.sudo().agri_cycle_id.analytic_account_id
            if account:
                move._get_agri_lines().filtered(
                    lambda line: not line.analytic_distribution).analytic_distribution = {str(account.id): 100.0}

    def _post(self, soft=True):
        # lines added after the crop cycle was chosen are charged to it as well
        self.filtered(lambda move: move.state == 'draft')._agri_charge_cycle()
        return super()._post(soft=soft)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    agri_unit_account_id = fields.Many2one(
        'account.analytic.account', string='Crop Cycle / Batch', compute='_compute_agri_unit_account', store=True,
        index='btree_not_null',
        help='The crop cycle or livestock batch in the analytic distribution of this line.')

    @api.depends('analytic_distribution')
    def _compute_agri_unit_account(self):
        AnalyticLine = self.env['account.analytic.line']
        shares = {line: [account_id for account_id, _percent
                         in AnalyticLine._agri_split_distribution(line.analytic_distribution)] for line in self}
        units = AnalyticLine._agri_unit_accounts({account_id for ids in shares.values() for account_id in ids})
        for line in self:
            line.agri_unit_account_id = next(
                (account_id for account_id in shares[line] if account_id in units), False)
