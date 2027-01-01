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
from odoo.exceptions import UserError, ValidationError

from .analytic_line import AGRI_COST_CATEGORIES

# The cost categories a new crop budget starts with.
BUDGET_CATEGORIES = ('input', 'labour', 'equipment', 'irrigation', 'other')


class AgricultureCropBudget(models.Model):
    """#84 Crop budget: one per crop cycle, planned by cost category.
    #85 Planned against actual cost, revenue and profit."""
    _name = 'agriculture.crop.budget'
    _description = 'Crop Budget'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(string='Reference', copy=False, readonly=True, default='New')
    cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', required=True, tracking=True, ondelete='cascade',
        index=True, domain=[('state', '!=', 'cancelled'), ('budget_ids', '=', False)])
    crop_id = fields.Many2one(related='cycle_id.crop_id', store=True)
    farm_id = fields.Many2one(related='cycle_id.farm_id', store=True)
    company_id = fields.Many2one(related='cycle_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    area = fields.Float(related='cycle_id.area')
    state = fields.Selection(
        [('draft', 'Draft'), ('approved', 'Approved'), ('closed', 'Closed')],
        string='Status', default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many(
        'agriculture.crop.budget.line', 'budget_id', string='Budget Lines',
        default=lambda self: [(0, 0, {'category': category}) for category in BUDGET_CATEGORIES])
    expected_yield = fields.Float(help='Total harvest quantity expected from the cycle.')
    expected_price = fields.Monetary(string='Expected Price / Unit')
    notes = fields.Text()

    planned_cost = fields.Monetary(compute='_compute_planned', store=True)
    planned_revenue = fields.Monetary(compute='_compute_planned', store=True)
    planned_profit = fields.Monetary(compute='_compute_planned', store=True)
    actual_cost = fields.Monetary(compute='_compute_actual')
    actual_revenue = fields.Monetary(compute='_compute_actual')
    actual_profit = fields.Monetary(compute='_compute_actual')
    cost_variance = fields.Monetary(
        string='Cost Difference', compute='_compute_actual', help='Actual minus planned. Positive: over budget.')
    revenue_variance = fields.Monetary(
        string='Revenue Difference', compute='_compute_actual', help='Actual minus planned.')
    profit_variance = fields.Monetary(
        string='Profit Difference', compute='_compute_actual', help='Actual minus planned.')
    over_budget = fields.Boolean(compute='_compute_actual')
    percent_used = fields.Float(
        string='% Used', compute='_compute_actual', help='Actual cost as a share of the planned cost.')

    _cycle_uniq = models.Constraint('UNIQUE(cycle_id)', 'This crop cycle already has a budget.')

    # ------------------------------------------------------------------ computes
    @api.depends('line_ids.planned', 'expected_yield', 'expected_price')
    def _compute_planned(self):
        for budget in self:
            budget.planned_cost = sum(budget.line_ids.mapped('planned'))
            budget.planned_revenue = budget.expected_yield * budget.expected_price
            budget.planned_profit = budget.planned_revenue - budget.planned_cost

    @api.depends('planned_cost', 'planned_revenue', 'cycle_id')
    def _compute_actual(self):
        for budget in self:
            # the figures of the crop cycle itself, so both screens always agree
            cycle = budget.cycle_id
            budget.actual_cost = cycle.total_cost
            budget.actual_revenue = cycle.revenue
            budget.actual_profit = cycle.profit
            budget.cost_variance = budget.actual_cost - budget.planned_cost
            budget.revenue_variance = budget.actual_revenue - budget.planned_revenue
            budget.profit_variance = budget.actual_profit - budget.planned_profit
            budget.over_budget = budget.planned_cost > 0 and budget.cost_variance > 0
            budget.percent_used = budget.actual_cost / budget.planned_cost if budget.planned_cost else 0.0

    # ------------------------------------------------------------------ values taken from the cycle
    def _fill_from_cycle(self):
        """Start from what the crop cycle already plans; amounts entered on the budget are kept."""
        for budget in self.filtered('cycle_id'):
            cycle = budget.cycle_id
            # read both first: changing the budget writes its own plan back to the cycle
            planned_cost = cycle.planned_cost
            planned_yield = cycle.planned_yield or cycle.variety_id.expected_yield_per_acre * cycle.area
            other = budget.line_ids.filtered(lambda line: line.category == 'other')[:1]
            if planned_cost and other and not any(budget.line_ids.mapped('planned')):
                other.planned = planned_cost
            if not budget.expected_yield:
                budget.expected_yield = planned_yield
            if not budget.expected_price:
                budget.expected_price = cycle.crop_id.product_tmpl_id.list_price

    @api.onchange('cycle_id')
    def _onchange_cycle_id(self):
        self._fill_from_cycle()

    def _sync_cycle(self):
        """The crop cycle shows the planned yield and cost of its budget."""
        for budget in self:
            budget.cycle_id.write({
                'planned_yield': budget.expected_yield, 'planned_cost': budget.planned_cost})

    # ------------------------------------------------------------------ CRUD
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.crop.budget') or 'New'
        budgets = super().create(vals_list)
        budgets._fill_from_cycle()
        budgets._sync_cycle()
        return budgets

    def write(self, vals):
        res = super().write(vals)
        if {'line_ids', 'expected_yield', 'cycle_id'} & vals.keys():
            self._sync_cycle()
        return res

    # ------------------------------------------------------------------ lifecycle
    def action_approve(self):
        for budget in self.filtered(lambda b: b.state == 'draft'):
            if budget.planned_cost <= 0:
                raise UserError(self.env._("Enter the planned amounts of %s before approving it.", budget.name))
            budget.state = 'approved'
        return True

    def action_close(self):
        self.filtered(lambda b: b.state == 'approved').state = 'closed'
        return True

    def action_draft(self):
        self.filtered(lambda b: b.state != 'draft').state = 'draft'
        return True


class AgricultureCropBudgetLine(models.Model):
    _name = 'agriculture.crop.budget.line'
    _description = 'Crop Budget Line'
    _order = 'budget_id, id'

    budget_id = fields.Many2one('agriculture.crop.budget', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='budget_id.company_id', store=True)
    currency_id = fields.Many2one(related='budget_id.currency_id')
    category = fields.Selection(AGRI_COST_CATEGORIES, required=True)
    planned = fields.Monetary()
    actual = fields.Monetary(compute='_compute_actual')
    variance = fields.Monetary(
        string='Difference', compute='_compute_actual', help='Actual minus planned. Positive: over budget.')
    percent_used = fields.Float(string='% Used', compute='_compute_actual')

    _category_uniq = models.Constraint(
        'UNIQUE(budget_id, category)', 'Each cost category appears once in a budget.')

    @api.constrains('planned')
    def _check_planned(self):
        if any(line.planned < 0 for line in self):
            raise ValidationError(self.env._("A planned cost cannot be negative."))

    @api.depends('category', 'planned', 'budget_id.cycle_id', 'budget_id.line_ids.category')
    def _compute_actual(self):
        AnalyticLine = self.env['account.analytic.line'].sudo()
        for budget in self.budget_id:
            planned_categories = set(budget.line_ids.mapped('category'))
            account = budget.cycle_id.analytic_account_id
            spent = dict.fromkeys(planned_categories, 0.0)
            if account:
                domain = AnalyticLine._agri_account_domain(account) + AnalyticLine._agri_side_domain()
                for category, amount in AnalyticLine._read_group(domain, ['agri_category'], ['amount:sum']):
                    # a cost with no budget line of its own is counted in "Other"
                    bucket = category if category in planned_categories else 'other'
                    spent[bucket] = spent.get(bucket, 0.0) - amount
            for line in self.filtered(lambda budget_line: budget_line.budget_id == budget):
                line.actual = spent.get(line.category, 0.0)
        for line in self:
            if not line.budget_id:
                line.actual = 0.0
            line.variance = line.actual - line.planned
            # a fraction: the percentage widget shows 0.4 as 40%
            line.percent_used = line.actual / line.planned if line.planned else 0.0

    def write(self, vals):
        res = super().write(vals)
        if 'planned' in vals:
            self.budget_id._sync_cycle()
        return res
