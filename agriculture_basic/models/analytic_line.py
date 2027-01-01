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

AGRI_COST_CATEGORIES = [
    ('input', 'Inputs (seed, fertilizer, chemicals)'),
    ('labour', 'Labour (Timesheets)'),
    ('equipment', 'Equipment'),
    ('irrigation', 'Irrigation'),
    ('feed', 'Feed'),
    ('medicine', 'Medicine / Vet'),
    ('livestock', 'Livestock Purchase'),
    ('other', 'Other'),
]


# Sales posted from invoices carry this category, so revenue has a name next to the cost categories.
AGRI_REVENUE_CATEGORY = ('revenue', 'Revenue (sales)')

# Cost category of a vendor bill line, from the agriculture type of its product.
PRODUCT_COST_CATEGORIES = {
    'seed': 'input', 'fertilizer': 'input', 'pesticide': 'input',
    'feed': 'feed', 'medicine': 'medicine', 'livestock': 'livestock',
}


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    agri_category = fields.Selection(AGRI_COST_CATEGORIES + [AGRI_REVENUE_CATEGORY],
                                     string='Agriculture Category', index=True)
    agri_unit_account_id = fields.Many2one(
        'account.analytic.account', string='Crop Cycle / Batch', compute='_compute_agri_unit_account', store=True,
        index='btree_not_null',
        help='The analytic account of the line, whichever plan column holds it: one field to group and filter by.')
    agri_cost = fields.Monetary(
        'Cost', compute='_compute_agri_sides', store=True,
        help='What the line costs the crop cycle or batch, as a positive number.')
    agri_revenue = fields.Monetary(
        'Revenue', compute='_compute_agri_sides', store=True,
        help='What the crop cycle or batch earns with the line, less what was refunded.')

    @api.depends('account_id')
    def _compute_agri_unit_account(self):
        accounts_by_line = {line: line._get_analytic_accounts() for line in self}
        units = self._agri_unit_accounts({account.id for accounts in accounts_by_line.values() for account in accounts})
        for line, accounts in accounts_by_line.items():
            # a line can also carry the account of another plan, a project for example
            line.agri_unit_account_id = accounts.filtered(lambda account: account.id in units)[:1] or accounts[:1]

    @api.depends('amount', 'agri_category', 'agri_unit_account_id')
    def _compute_agri_sides(self):
        """Same split as _agri_side_domain(), as two amounts that reports can add up."""
        costs = dict(AGRI_COST_CATEGORIES)
        units = self._agri_unit_accounts(self.filtered(lambda line: not line.agri_category).agri_unit_account_id.ids)
        for line in self:
            is_revenue = line.agri_category == AGRI_REVENUE_CATEGORY[0]
            is_cost = line.agri_category in costs
            if not line.agri_category and line.agri_unit_account_id.id in units:
                is_revenue, is_cost = line.amount > 0, line.amount < 0
            line.agri_cost = -line.amount if is_cost else 0.0
            line.agri_revenue = line.amount if is_revenue else 0.0

    @api.model
    def _agri_account_vals(self, account):
        """Column values that put a line on `account`: every plan has its own column
        (only the project plan uses account_id), so writing account_id alone would leave the
        crop cycle / batch balance and its analytic lines empty."""
        return {account.plan_id._column_name(): account.id}

    @api.model
    def _agri_lines_action(self, account, name, revenue=False):
        """Cost (or revenue) lines of a crop cycle / batch, grouped by category: inputs, labour, equipment ..."""
        view = self.env.ref('agriculture_basic.view_agri_cost_line_list')
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': 'account.analytic.line',
            'view_mode': 'list,pivot,form', 'views': [(view.id, 'list'), (False, 'pivot'), (False, 'form')],
            'domain': self._agri_account_domain(account) + self._agri_side_domain(revenue),
            'context': {'create': False, 'group_by': ['agri_category']},
        }

    @api.model
    def _agri_split_distribution(self, distribution):
        """[(analytic account id, percent)] of an analytic distribution. A key can name several accounts of
        different plans ("12,34": one account of each plan, both at the percent of the key)."""
        found = []
        for key, percent in (distribution or {}).items():
            for part in str(key).split(','):
                if part.strip().isdigit():
                    found.append((int(part), percent))
        return found

    @api.model
    def _agri_unit_accounts(self, account_ids):
        """Of these analytic account ids, the ones that belong to a crop cycle or livestock batch."""
        found = set()
        for model in ('agriculture.crop.cycle', 'agriculture.flock'):
            if model in self.env:
                records = self.env[model].sudo().search([
                    ('analytic_account_id', 'in', list(account_ids))
                ])
                found |= set(records.analytic_account_id.ids)
        return found

    @api.model
    def _agri_default_category(self, vals):
        """Category of a line that has none. A vendor bill is a cost and a customer invoice is revenue whatever
        the sign, so refunds net against what they refund, and the two cost of goods sold lines of an invoice
        cancel out (the crop cycle or batch already carries the cost of what it produced)."""
        move = self.env['account.move.line'].sudo().browse(vals.get('move_line_id')).move_id
        if move.is_purchase_document(include_receipts=True):
            product = self.env['product.product'].sudo().browse(vals.get('product_id'))
            return PRODUCT_COST_CATEGORIES.get(product.agri_type, 'other')
        if move.is_sale_document(include_receipts=True) or (vals.get('amount') or 0.0) > 0:
            return AGRI_REVENUE_CATEGORY[0]
        return False

    @api.model_create_multi
    def create(self, vals_list):
        # what bills, invoices and sales charge to a crop cycle or batch gets its category here
        columns = self._get_plan_fnames()
        untagged = [v for v in vals_list if not v.get('agri_category')]
        account_ids = {v[c] for v in untagged for c in columns if v.get(c)}
        if account_ids:
            mine = self._agri_unit_accounts(account_ids)
            for vals in untagged:
                if any(vals.get(c) in mine for c in columns):
                    vals['agri_category'] = self._agri_default_category(vals)
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if set(self._get_plan_fnames()) & set(vals):
            for name in ('agri_unit_account_id', 'agri_cost', 'agri_revenue'):
                self.env.add_to_compute(self._fields[name], self)
        return res

    @api.model
    def _agri_account_domain(self, accounts):
        """Lines of the given analytic accounts, whichever plan column holds the account.

        auto_account_id searches every plan column at once."""
        return [('auto_account_id', 'in', accounts.ids)]

    @api.model
    def _agri_side_domain(self, revenue=False):
        """Cost lines are the lines of a cost category (a return of stock nets against the cost it reverses);
        revenue is the sales on the account, less what was refunded."""
        costs = list(dict(AGRI_COST_CATEGORIES))
        if revenue:
            return ['|', ('agri_category', '=', AGRI_REVENUE_CATEGORY[0]),
                    '&', ('amount', '>', 0), ('agri_category', '=', False)]
        return ['|', ('agri_category', 'in', costs),
                '&', ('amount', '<', 0), ('agri_category', '=', False)]

    @api.model
    def _agri_totals(self, accounts):
        """{analytic account: (cost, revenue)} as positive numbers, for the accounts that have any line.

        Every analytic plan has a column of its own, so there are two queries per plan, whatever the number of
        accounts."""
        Line = self.sudo()
        totals = {}
        for plan, plan_accounts in accounts.sudo().grouped('root_plan_id').items():
            column = plan._column_name()
            domain = [(column, 'in', plan_accounts.ids)]
            for index, (sign, is_revenue) in enumerate(((-1, False), (1, True))):
                for account, amount in Line._read_group(
                        domain + self._agri_side_domain(is_revenue), [column], ['amount:sum']):
                    totals.setdefault(account.id, [0.0, 0.0])[index] = sign * amount
        return {account: tuple(totals[account.id]) for account in accounts if account.id in totals}
