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
from datetime import datetime, time

from odoo import api, fields, models


class AiKitBudget(models.Model):
    _name = "ai.kit.budget"
    _description = "AI Kit Budget"
    _order = "company_id, user_id, feature, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, ondelete="cascade", default=lambda self: self.env.company,
    )
    user_id = fields.Many2one(
        "res.users", string="User", ondelete="cascade",
        help="Leave empty for a limit shared by the whole company. "
             "Set a user to limit that person only.",
    )
    per_user = fields.Boolean(
        string="Apply To Each User",
        help="The limit applies separately to every user instead of being shared.",
    )
    feature = fields.Selection(
        selection=lambda self: self.env["ai.kit.usage"]._fields["feature"]._description_selection(self.env),
        help="Leave empty to count every feature.",
    )
    assistant_id = fields.Many2one(
        "ai.kit.assistant", string="Assistant", ondelete="cascade",
        help="Leave empty to count every assistant.",
    )
    period = fields.Selection(
        selection=[("daily", "Daily"), ("monthly", "Monthly")], required=True, default="monthly",
    )
    currency_id = fields.Many2one(
        "res.currency", required=True,
        default=lambda self: self.env.ref("base.USD", raise_if_not_found=False) or self.env.company.currency_id,
    )
    amount = fields.Monetary(string="Limit", currency_field="currency_id", required=True)
    warning_percent = fields.Integer(string="Warn At (%)", default=80)
    spent = fields.Monetary(
        string="Spent This Period", currency_field="currency_id", compute="_compute_spent",
        help="For a per-user limit, the highest amount spent by a single user.",
    )
    spent_percent = fields.Float(string="Used (%)", compute="_compute_spent")

    _amount_positive = models.Constraint("CHECK (amount > 0)", "The limit must be positive.")
    _warning_percent_range = models.Constraint(
        "CHECK (warning_percent >= 0 AND warning_percent <= 100)",
        "The warning threshold must be between 0 and 100.",
    )

    @api.depends("amount", "period", "feature", "user_id", "per_user", "company_id", "assistant_id")
    def _compute_spent(self):
        totals = self._read_spending()
        for budget in self:
            if budget.per_user and not budget.user_id:
                users = {key[2] for key in totals if key[0] == budget.company_id.id}
                spent = max((budget._spent_for(totals, user_id) for user_id in users), default=0.0)
            else:
                spent = budget._spent_for(totals, budget.user_id.id)
            budget.spent = spent
            budget.spent_percent = 100 * spent / budget.amount if budget.amount else 0.0

    @api.model
    def _period_start(self, period):
        """Start of the current period, as a naive UTC datetime."""
        today = fields.Date.context_today(self)
        if period == "monthly":
            today = today.replace(day=1)
        return datetime.combine(today, time.min)

    def _read_spending(self):
        """Return ``{(company_id, period, user_id, feature, assistant_id): cost}`` for the budgets' companies.

        One grouped query per period, whatever the number of budgets.
        """
        totals = {}
        # sudo: budgets are enforced on every user, including those who cannot read the usage log.
        Usage = self.env["ai.kit.usage"].sudo()
        for period in set(self.mapped("period")):
            rows = Usage._read_group(
                [
                    ("company_id", "in", self.company_id.ids),
                    ("create_date", ">=", self._period_start(period)),
                ],
                ["company_id", "user_id", "feature", "assistant_id"],
                ["cost:sum"],
            )
            for company, user, feature, assistant, cost in rows:
                totals[company.id, period, user.id, feature, assistant.id] = cost
        return totals

    def _spent_for(self, totals, user_id):
        """Sum the spending this budget counts, for one user or (``user_id`` falsy) everyone."""
        self.ensure_one()
        return sum(
            cost
            for (company_id, period, usage_user_id, feature, assistant_id), cost in totals.items()
            if company_id == self.company_id.id
            and period == self.period
            and (not user_id or usage_user_id == user_id)
            and (not self.feature or feature == self.feature)
            and (not self.assistant_id or assistant_id == self.assistant_id.id)
        )

    @api.model
    def _get_status(self, user, company, feature, assistant=None):
        """Tell whether ``user`` may spend on ``feature`` now, optionally through ``assistant``.

        :returns: ``{"state": "ok" | "warning" | "blocked", "budget": name, "percent": float}``
        """
        # sudo: see _read_spending; users are subject to budgets they cannot read.
        budgets = self.sudo().search([
            ("company_id", "=", company.id),
            ("user_id", "in", [False, user.id]),
            ("feature", "in", [False, feature]),
            ("assistant_id", "in", [False, assistant.id] if assistant else [False]),
        ])
        result = {"state": "ok", "budget": False, "percent": 0.0}
        if not budgets:
            return result
        totals = budgets._read_spending()
        for budget in budgets:
            scoped_user_id = user.id if (budget.per_user or budget.user_id) else False
            spent = budget._spent_for(totals, scoped_user_id)
            percent = 100 * spent / budget.amount
            if percent >= 100:
                return {"state": "blocked", "budget": budget.name, "percent": percent}
            if percent >= budget.warning_percent and percent > result["percent"]:
                result = {"state": "warning", "budget": budget.name, "percent": percent}
        return result
