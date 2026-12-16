# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Vendor bills against the budgets: a warning when a draft bill
would take an approved budget line over its planned amount, and an
optional block on posting for non-managers."""
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = 'res.company'

    budget_block_bills = fields.Boolean(
        string="Block over-budget bills",
        help="Only accounting managers can post a vendor bill that takes an "
             "approved budget line over its planned amount.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    budget_block_bills = fields.Boolean(related='company_id.budget_block_bills',
                                        readonly=False)


class AccountMove(models.Model):
    _inherit = 'account.move'

    budget_overrun_note = fields.Text(
        string="Budget Warning", compute='_compute_budget_overrun_note',
        help="Approved budget lines this bill would take over their planned "
             "amount.")

    def _budget_impact(self):
        """{budget line: amount of this bill counted on it} for the expense
        lines of approved budgets that follow the bill's accounts on its
        date (the analytic share when the budget line has an analytic
        account)."""
        self.ensure_one()
        impact = {}
        items = self.invoice_line_ids.filtered(lambda l: l.display_type == 'product' and l.account_id)
        if not items or not self.date:
            return impact
        candidates = self.env['budget.lines'].search([
            ('budget_id.state', '=', 'approved'),
            ('company_id', '=', self.company_id.id),
            ('general_budget_id.position_type', '=', 'expense'),
            ('general_budget_id.account_ids', 'in', items.account_id.ids),
            ('date_from', '<=', self.date), ('date_to', '>=', self.date)])
        sign = -1 if self.move_type == 'in_refund' else 1
        for budget_line in candidates:
            accounts = budget_line.general_budget_id.account_ids
            amount = 0.0
            for item in items.filtered(lambda l: l.account_id in accounts):
                share = 1.0
                if budget_line.analytic_account_id:
                    share = sum(percent for key, percent in (item.analytic_distribution or {}).items()
                                if str(budget_line.analytic_account_id.id) in key.split(',')) / 100.0
                amount += abs(item.balance) * share * sign
            if amount:
                impact[budget_line] = amount
        return impact

    @api.depends('state', 'move_type', 'date', 'invoice_line_ids.balance',
                 'invoice_line_ids.account_id', 'invoice_line_ids.analytic_distribution')
    def _compute_budget_overrun_note(self):
        for move in self:
            note = False
            if move.state == 'draft' and move.move_type in ('in_invoice', 'in_refund'):
                rows = []
                impact = move._budget_impact()
                self.env['budget.lines'].concat(impact).invalidate_recordset(
                    self.env['budget.lines']._live_fields)
                for budget_line, amount in impact.items():
                    after = budget_line.actual_amount + amount
                    if amount > 0 and budget_line.currency_id.compare_amounts(
                            after, budget_line.planned_amount) > 0:
                        rows.append(_("%(budget)s / %(position)s%(analytic)s: %(after)s of %(planned)s planned",
                                      budget=budget_line.budget_id.name,
                                      position=budget_line.general_budget_id.name,
                                      analytic=budget_line.analytic_account_id
                                      and ' (%s)' % budget_line.analytic_account_id.name or '',
                                      after=budget_line.currency_id.format(after),
                                      planned=budget_line.currency_id.format(budget_line.planned_amount)))
                note = '\n'.join(rows) or False
            move.budget_overrun_note = note

    def _post(self, soft=True):
        blocked = self.filtered(
            lambda m: m.move_type == 'in_invoice' and m.company_id.budget_block_bills
            and m.budget_overrun_note)
        if blocked and not self.env.user.has_group('account.group_account_manager'):
            raise UserError(_("These bills go over budget and only an accounting manager "
                              "can post them:\n%s",
                              '\n'.join('%s: %s' % (m.display_name, m.budget_overrun_note)
                                        for m in blocked)))
        budgets = self.env['budget.budget']
        for move in self.filtered(lambda m: m.move_type in ('in_invoice', 'in_refund')):
            budgets |= self.env['budget.lines'].concat(move._budget_impact()).budget_id
        posted = super()._post(soft=soft)
        # alerts at once instead of waiting for the daily check
        budgets.filtered(lambda b: b.alert_threshold > 0).sudo()._check_budget_alerts()
        return posted
