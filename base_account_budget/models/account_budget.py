# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Budgets: budgetary positions (groups of accounts, expense or revenue),
budgets for a period and their lines (planned amount per position and,
optionally, analytic account) compared with the posted actuals."""
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AccountBudgetPost(models.Model):
    """Budgetary position: the accounts whose movements a budget line
    follows, and whether they are costs or income."""
    _name = "account.budget.post"
    _order = "name"
    _description = "Budgetary Position"

    name = fields.Char(string="Name", required=True)
    position_type = fields.Selection(
        selection=[('expense', 'Expense'), ('revenue', 'Revenue')],
        string="Type", required=True, default='expense',
        help="Expense: actuals are the debit balance of the accounts "
             "(costs). Revenue: the credit balance (income). Amounts are "
             "entered and shown as positive numbers in both cases.")
    account_ids = fields.Many2many('account.account', 'account_budget_rel',
                                   'budget_id', 'account_id', string="Accounts")
    budget_line = fields.One2many('budget.lines', 'general_budget_id',
                                  string="Budget Lines")
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)

    @api.constrains('account_ids', 'name')
    def _check_account_ids(self):
        for position in self:
            if not position.account_ids:
                raise ValidationError(_("Add at least one account to the "
                                        "budgetary position %s.", position.name))


class Budget(models.Model):
    """Budget of a period: its lines and their totals, approved and closed
    by the accountants."""
    _name = "budget.budget"
    _description = "Budget"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, name'

    name = fields.Char(string="Budget Name", required=True)
    creating_user_id = fields.Many2one('res.users', string="Responsible",
                                       default=lambda self: self.env.user)
    date_from = fields.Date(string="Start Date", required=True)
    date_to = fields.Date(string="End Date", required=True)
    state = fields.Selection(
        selection=[('draft', 'Draft'), ('approved', 'Approved'),
                   ('closed', 'Closed'), ('cancel', 'Cancelled')],
        string="Status", default='draft', index=True, required=True,
        readonly=True, copy=False, tracking=True)
    budget_line = fields.One2many('budget.lines', 'budget_id',
                                  string="Budget Lines", copy=True)
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    planned_total = fields.Monetary(string="Planned",
                                    compute='_compute_totals')
    actual_total = fields.Monetary(string="Actual", compute='_compute_totals')
    used_percent = fields.Float(string="Used (%)", compute='_compute_totals',
                                help="Actual as a share of planned (budget cards).")
    overspent = fields.Boolean(string="Over Budget", compute='_compute_totals',
                               help="At least one expense line spent more "
                                    "than planned.")
    alert_threshold = fields.Float(
        string="Alert at (%)", default=90.0, digits=(16, 0),
        help="While the budget is approved, the responsible gets an activity "
             "when an expense line uses this share of its planned amount, and "
             "again when it goes over budget. 0 turns the alerts off.")

    _period_order = models.Constraint(
        'CHECK (date_from <= date_to)',
        'The end date of a budget must be after its start date.')

    # allowed moves between states: target -> states it can come from
    _state_flow = {
        'approved': ('draft',),
        'closed': ('approved',),
        'cancel': ('draft', 'approved'),
        'draft': ('cancel',),
    }

    @api.depends('budget_line.planned_amount', 'budget_line.actual_amount',
                 'budget_line.overspent')
    @api.depends_context('budget_period')
    def _compute_totals(self):
        for budget in self:
            lines = budget.budget_line
            budget.planned_total = sum(lines.mapped('planned_amount'))
            budget.actual_total = sum(lines.mapped('actual_amount'))
            budget.overspent = any(lines.mapped('overspent'))
            budget.used_percent = 100.0 * budget.actual_total / budget.planned_total \
                if budget.planned_total else 0.0

    def _move_to(self, target):
        """Move the budgets to ``target`` when the flow allows it."""
        for budget in self:
            if budget.state not in self._state_flow[target]:
                labels = dict(self._fields['state']._description_selection(self.env))
                raise UserError(_("%(budget)s is %(state)s: it cannot be set to %(target)s.",
                                  budget=budget.name, state=labels[budget.state],
                                  target=labels[target]))
        self.write({'state': target})
        return True

    def action_approve(self):
        if any(not budget.budget_line for budget in self):
            raise UserError(_("Add the budget lines before approving."))
        return self._move_to('approved')

    def action_close(self):
        return self._move_to('closed')

    def action_cancel(self):
        return self._move_to('cancel')

    def action_reset_to_draft(self):
        return self._move_to('draft')

    @api.model
    def _cron_budget_alerts(self):
        """Daily: alert the responsible of approved budgets whose expense
        lines reached the alert share or went over budget."""
        self.search([('state', '=', 'approved'), ('alert_threshold', '>', 0)])._check_budget_alerts()

    def _check_budget_alerts(self):
        """One activity and one chatter note per line and stage (threshold,
        over budget); a line back under the threshold is alerted again."""
        stage_labels = dict(self.env['budget.lines']._fields['alert_stage']._description_selection(self.env))
        # actuals are computed from the journal items: read them fresh
        self.budget_line.invalidate_recordset(self.env['budget.lines']._live_fields)
        for budget in self:
            reached = {}
            for line in budget.budget_line.filtered(lambda l: l.position_type == 'expense'):
                stage = ('over' if line.overspent
                         else 'threshold' if line.progress >= budget.alert_threshold
                         else 'none')
                if stage == line.alert_stage:
                    continue
                if stage != 'none' and (line.alert_stage == 'none' or stage == 'over'):
                    reached.setdefault(stage, self.env['budget.lines'])
                    reached[stage] |= line
                line.alert_stage = stage
            for stage, lines in reached.items():
                names = ', '.join('%s (%s %%)' % (line.general_budget_id.name, round(line.progress))
                                  for line in lines)
                summary = _("%(budget)s: %(stage)s", budget=budget.name, stage=stage_labels[stage])
                budget.message_post(body=_("%(stage)s: %(lines)s",
                                           stage=stage_labels[stage], lines=names))
                budget.activity_schedule(
                    'mail.mail_activity_data_todo', summary=summary, note=names,
                    user_id=(budget.creating_user_id or self.env.user).id)

    def action_open_lines(self):
        """Lines of the budget in the analysis list."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'base_account_budget.act_budget_lines_view')
        action.update({'domain': [('budget_id', '=', self.id)],
                       'context': {'default_budget_id': self.id}})
        return action


class BudgetLines(models.Model):
    """Planned amount of a budgetary position (and analytic account) over a
    period, with the actuals posted so far."""
    _name = "budget.lines"
    _rec_name = "budget_id"
    _description = "Budget Line"
    _order = 'budget_id, date_from, id'

    budget_id = fields.Many2one('budget.budget', string="Budget",
                                ondelete='cascade', index=True, required=True)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string="Analytic Account",
        help="Only the actuals booked on this analytic account count. Empty: "
             "every movement of the position's accounts counts.")
    general_budget_id = fields.Many2one('account.budget.post',
                                        string="Budgetary Position", required=True)
    position_type = fields.Selection(related='general_budget_id.position_type')
    date_from = fields.Date(string="Start Date", required=True)
    date_to = fields.Date(string="End Date", required=True)
    phasing_method = fields.Selection(
        selection=[('even', 'Spread evenly'), ('date', 'At a date')],
        string="Phasing", required=True, default='even',
        help="How the planned amount falls due: day by day over the period, "
             "or all of it on one date.")
    phasing_date = fields.Date(string="Due On",
                               help="Date the whole planned amount is due "
                                    "(At a date); the end date when empty.")
    company_id = fields.Many2one(related='budget_id.company_id', store=True,
                                 string="Company", readonly=True)
    currency_id = fields.Many2one(related='budget_id.currency_id')
    planned_amount = fields.Monetary(string="Planned", required=True)
    planned_to_date = fields.Monetary(
        string="Planned to Date", compute='_compute_planned_to_date',
        help="Share of the planned amount due by today, after the phasing.")
    actual_amount = fields.Monetary(
        string="Actual", compute='_compute_actual_amount',
        help="Posted movements of the position's accounts in the period (and "
             "on the analytic account, if any), as a positive cost or income.")
    variance_amount = fields.Monetary(
        string="Variance", compute='_compute_variance',
        help="Positive when better than planned to date: cost below plan, or "
             "income above plan; negative when worse.")
    progress = fields.Float(string="Used (%)", compute='_compute_variance',
                            help="Actual as a percentage of the planned amount.")
    overspent = fields.Boolean(string="Over Budget", compute='_compute_variance',
                               help="Expense line whose actual is above the "
                                    "planned amount.")
    alert_stage = fields.Selection(
        selection=[('none', 'Under the alert share'), ('threshold', 'Alert share reached'),
                   ('over', 'Over budget')],
        string="Alert Sent", default='none', copy=False, readonly=True,
        help="Last alert sent to the responsible for this line.")

    # computed from the journal items, not cached across postings
    _live_fields = ['actual_amount', 'variance_amount', 'progress', 'overspent']

    _line_period_order = models.Constraint(
        'CHECK (date_from <= date_to)',
        'The end date of a budget line must be after its start date.')
    _planned_not_negative = models.Constraint(
        'CHECK (planned_amount >= 0)',
        'Enter planned amounts as positive numbers; the budgetary position '
        'says whether they are costs or income.')

    @api.constrains('date_from', 'date_to', 'budget_id')
    def _check_inside_budget(self):
        for line in self:
            budget = line.budget_id
            if line.date_from < budget.date_from or line.date_to > budget.date_to:
                raise ValidationError(_(
                    "The line %(position)s (%(start)s - %(end)s) is outside the "
                    "period of %(budget)s.", position=line.general_budget_id.name,
                    start=line.date_from, end=line.date_to, budget=budget.name))

    @api.constrains('general_budget_id', 'analytic_account_id', 'budget_id')
    def _check_line_companies(self):
        for line in self:
            company = line.budget_id.company_id
            if line.general_budget_id.company_id != company:
                raise ValidationError(_("The budgetary position %s belongs to "
                                        "another company.", line.general_budget_id.name))
            analytic_company = line.analytic_account_id.company_id
            if analytic_company and analytic_company != company:
                raise ValidationError(_("The analytic account %s belongs to "
                                        "another company.", line.analytic_account_id.name))

    def _actual_period(self):
        """(start, end) of the actuals: the line's dates, limited to the
        ``budget_period`` of the context, if any."""
        self.ensure_one()
        start, end = self.date_from, self.date_to
        period = self.env.context.get('budget_period')
        if period:
            start = max(start, fields.Date.to_date(period[0]))
            end = min(end, fields.Date.to_date(period[1]))
        return start, end

    @api.depends('general_budget_id.account_ids', 'analytic_account_id',
                 'date_from', 'date_to')
    @api.depends_context('budget_period')
    def _compute_actual_amount(self):
        for line in self:
            accounts = line.general_budget_id.account_ids
            start, end = line._actual_period() if line.date_from else (None, None)
            if not accounts or not start or start > end:
                line.actual_amount = 0.0
                continue
            if line.analytic_account_id:
                # analytic lines of posted entries, distribution % applied;
                # their amount is the opposite of the journal item balance
                column = line.analytic_account_id.plan_id._column_name()
                groups = self.env['account.analytic.line']._read_group([
                    (column, '=', line.analytic_account_id.id),
                    ('general_account_id', 'in', accounts.ids),
                    ('company_id', '=', line.company_id.id),
                    ('date', '>=', start), ('date', '<=', end),
                ], [], ['amount:sum'])
                balance = -(groups[0][0] or 0.0)
            else:
                groups = self.env['account.move.line']._read_group([
                    ('account_id', 'in', accounts.ids),
                    ('parent_state', '=', 'posted'),
                    ('company_id', '=', line.company_id.id),
                    ('date', '>=', start), ('date', '<=', end),
                ], [], ['balance:sum'])
                balance = groups[0][0] or 0.0
            line.actual_amount = balance if line.position_type == 'expense' else -balance

    @api.depends('planned_amount', 'phasing_method', 'phasing_date',
                 'date_from', 'date_to')
    @api.depends_context('budget_as_of')
    def _compute_planned_to_date(self):
        as_of = fields.Date.to_date(self.env.context.get('budget_as_of')) \
            or fields.Date.context_today(self)
        for line in self:
            if not line.date_from or not line.date_to:
                line.planned_to_date = 0.0
            elif line.phasing_method == 'date':
                due = line.phasing_date or line.date_to
                line.planned_to_date = line.planned_amount if as_of >= due else 0.0
            elif as_of < line.date_from:
                line.planned_to_date = 0.0
            elif as_of >= line.date_to:
                line.planned_to_date = line.planned_amount
            else:
                days = (line.date_to - line.date_from).days + 1
                elapsed = (as_of - line.date_from).days + 1
                line.planned_to_date = line.currency_id.round(
                    line.planned_amount * elapsed / days)

    @api.depends('actual_amount', 'planned_to_date', 'planned_amount')
    @api.depends_context('budget_as_of', 'budget_period')
    def _compute_variance(self):
        for line in self:
            gap = line.actual_amount - line.planned_to_date
            line.variance_amount = -gap if line.position_type == 'expense' else gap
            line.progress = (line.actual_amount / line.planned_amount * 100.0
                             if line.planned_amount else 0.0)
            line.overspent = (line.position_type == 'expense'
                              and line.currency_id.compare_amounts(
                                  line.actual_amount, line.planned_amount) > 0)

    def _planned_between(self, start, end):
        """Part of the planned amount of the line that falls between
        ``start`` and ``end`` (both included): by days when spread evenly,
        all of it when the due date is in the window."""
        self.ensure_one()
        if not self.date_from or not self.date_to:
            return 0.0
        if self.phasing_method == 'date':
            due = self.phasing_date or self.date_to
            return self.planned_amount if start <= due <= end else 0.0
        first, last = max(start, self.date_from), min(end, self.date_to)
        if first > last:
            return 0.0
        days = (self.date_to - self.date_from).days + 1
        return self.currency_id.round(self.planned_amount * ((last - first).days + 1) / days)

    @api.onchange('budget_id')
    def _onchange_budget_dates(self):
        for line in self:
            if line.budget_id and not line.date_from:
                line.date_from = line.budget_id.date_from
                line.date_to = line.budget_id.date_to

    def action_open_journal_items(self):
        """Journal items behind the actual amount."""
        self.ensure_one()
        start, end = self._actual_period()
        domain = [('account_id', 'in', self.general_budget_id.account_ids.ids),
                  ('parent_state', '=', 'posted'),
                  ('company_id', '=', self.company_id.id),
                  ('date', '>=', start), ('date', '<=', end)]
        if self.analytic_account_id:
            domain.append(('analytic_distribution', 'in', [self.analytic_account_id.id]))
        action = self.env['ir.actions.act_window']._for_xml_id(
            'account.action_account_moves_all')
        action.update({'domain': domain, 'context': {},
                       'name': _("Actuals of %s", self.general_budget_id.name)})
        return action
