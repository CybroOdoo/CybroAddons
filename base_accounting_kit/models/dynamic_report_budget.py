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
"""Budget Performance report: the budgets of base_account_budget
compared with the posted actuals of a period, on the kit's report engine
(screen, PDF, Excel, CSV)."""
from odoo import _, fields, models
from odoo.tools.misc import formatLang

from .report_company import get_report_branches


class DynamicBudgetReport(models.AbstractModel):
    """Budgets overlapping the period, their positions grouped as revenue
    and expense (a total per group), unfolded into the budget lines.
    Planned is the part of each line planned inside the period, Actual the
    posted movements of the period (``budget.lines`` computations)."""
    _name = 'account.dynamic.report.budget'
    _inherit = 'account.dynamic.report'
    _description = 'Budget Performance'

    _filters = ('date', 'analytic')
    _comparison = True

    def _report_title(self):
        return _("Budget Performance")

    def _option_defs(self):
        return [{'key': 'budget_scope', 'label': _("Budgets"), 'type': 'select',
                 'default': 'running',
                 'values': {'running': _("Approved and closed"),
                            'all': _("All, drafts included")}}]

    def _normalize_report_options(self, options):
        """Plus ``budget_ids``: only these budgets (any status), from a
        budget's Performance button."""
        res = super()._normalize_report_options(options)
        ids = [i for i in options.get('budget_ids') or [] if isinstance(i, int)]
        res['budget_ids'] = self.env['budget.budget'].search([('id', 'in', ids)]).ids if ids else []
        return res

    def _report_notice(self, options):
        if not options.get('budget_ids'):
            return super()._report_notice(options)
        names = self.env['budget.budget'].browse(options['budget_ids']).mapped('name')
        return _("Only %s.", ', '.join(names))

    def _periods(self, options):
        """(start, end) of the period, then of each comparison period."""
        periods = [(options['date_from'], options['date_to'])]
        periods += [(start, end) for start, end, _label
                    in self._comparison_periods(self.env.company, options)]
        return periods

    def _columns(self, options):
        columns = [{'name': _("Planned"), 'type': 'monetary'},
                   {'name': _("Actual"), 'type': 'monetary'},
                   {'name': _("Variance"), 'type': 'monetary'},
                   {'name': _("Used"), 'type': 'text'}]
        for _start, _end, label in self._comparison_periods(self.env.company, options):
            columns += [{'name': _("Planned %s", label), 'type': 'monetary'},
                        {'name': _("Actual %s", label), 'type': 'monetary'}]
        return columns

    # ------------------------------------------------------------------
    def _budget_lines(self, options):
        """Lines of the budgets of the report company overlapping the
        period (or a comparison period), limited to the analytic filter."""
        periods = self._periods(options)
        first = min(start for start, _end in periods if start)
        last = max(end for _start, end in periods)
        states = ['approved', 'closed'] + (['draft'] if options['budget_scope'] == 'all' else [])
        if options.get('budget_ids'):
            states = ['draft', 'approved', 'closed']
        domain = [('budget_id.state', 'in', states),
                  ('company_id', 'in', get_report_branches(self.env.company).ids),
                  ('date_from', '<=', last), ('date_to', '>=', first)]
        if options['analytic_ids']:
            domain.append(('analytic_account_id', 'in', options['analytic_ids']))
        if options.get('budget_ids'):
            domain.append(('budget_id', 'in', options['budget_ids']))
        return self.env['budget.lines'].search(domain)

    def _figures(self, lines, options):
        """[planned, actual] per period for ``lines``, flattened in the
        order of the columns (main period first)."""
        values = []
        for start, end in self._periods(options):
            planned = sum(line._planned_between(start, end) for line in lines)
            actual = sum(lines.with_context(budget_period=(start, end)).mapped('actual_amount'))
            values.append((planned, actual))
        return values

    def _columns_of(self, figures, kind):
        """Columns of a row; the variance is positive when better than
        planned (cost below plan, income above plan), so red means worse."""
        (planned, actual), others = figures[0], figures[1:]
        used = formatLang(self.env, actual / planned * 100, digits=0) + ' %' if planned else ''
        variance = planned - actual if kind == 'expense' else actual - planned
        columns = [planned, actual, variance, used]
        for other_planned, other_actual in others:
            columns += [other_planned, other_actual]
        return columns

    def _lines(self, options):
        lines = []
        all_lines = self._budget_lines(options)
        empty = [''] * len(self._columns(options))
        for budget in all_lines.budget_id.sorted(lambda b: (b.date_from, b.name)):
            budget_lines = all_lines.filtered(lambda l: l.budget_id == budget)
            lines.append({'id': 'budget_%s' % budget.id, 'name': budget.name,
                          'level': 0, 'class': 'main', 'columns': empty})
            for kind, label in (('revenue', _("Total Revenue")), ('expense', _("Total Expenses"))):
                kind_lines = budget_lines.filtered(lambda l: l.position_type == kind)
                if not kind_lines:
                    continue
                for position in kind_lines.general_budget_id.sorted('name'):
                    position_lines = kind_lines.filtered(lambda l: l.general_budget_id == position)
                    lines.append({
                        'id': 'position_%s_%s' % (budget.id, position.id),
                        'name': position.name, 'level': 1,
                        'unfoldable': len(position_lines) > 1
                        or bool(position_lines.analytic_account_id),
                        'columns': self._columns_of(self._figures(position_lines, options), kind),
                    })
                lines.append({'id': 'total_%s_%s' % (budget.id, kind), 'name': label,
                              'level': 1, 'class': 'section',
                              'columns': self._columns_of(self._figures(kind_lines, options), kind)})
        return lines

    def _child_lines(self, options, line_id):
        kind, _sep, rest = line_id.partition('_')
        if kind != 'position':
            return []
        budget_id, _sep, position_id = rest.partition('_')
        lines = self._budget_lines(options).filtered(
            lambda l: str(l.budget_id.id) == budget_id and str(l.general_budget_id.id) == position_id)
        return [{
            'id': 'budgetline_%s' % line.id,
            'name': self._budget_line_label(line),
            'level': 2, 'parent_id': line_id,
            'columns': self._columns_of(self._figures(line, options), line.position_type),
        } for line in lines]

    @staticmethod
    def _budget_line_label(line):
        """Analytic account (or position) of a budget line, with its dates
        when they are not the budget's period."""
        name = line.analytic_account_id.name or line.general_budget_id.name
        budget = line.budget_id
        if (line.date_from, line.date_to) != (budget.date_from, budget.date_to):
            name = '%s (%s - %s)' % (name, line.date_from, line.date_to)
        return name

    def _line_action(self, options, line_id):
        kind, _sep, rest = line_id.partition('_')
        period = (options['date_from'], options['date_to'])
        if kind == 'budget' and rest.isdigit():
            budget = self.env['budget.budget'].browse(int(rest)).exists()
            return budget and {'type': 'ir.actions.act_window', 'res_model': 'budget.budget',
                               'res_id': budget.id, 'views': [(False, 'form')], 'target': 'current'}
        if kind == 'budgetline' and rest.isdigit():
            line = self.env['budget.lines'].browse(int(rest)).exists()
            return line and line.with_context(budget_period=period).action_open_journal_items()
        if kind == 'position':
            budget_id, _sep, position_id = rest.partition('_')
            lines = self._budget_lines(options).filtered(
                lambda l: str(l.budget_id.id) == budget_id and str(l.general_budget_id.id) == position_id)
            if len(lines) == 1:
                return lines.with_context(budget_period=period).action_open_journal_items()
            if lines:
                action = lines[0].with_context(budget_period=period).action_open_journal_items()
                analytic = lines.analytic_account_id
                domain = [term for term in action['domain'] if term[0] != 'analytic_distribution']
                if analytic and all(lines.mapped('analytic_account_id')):
                    domain.append(('analytic_distribution', 'in', analytic.ids))
                action['domain'] = domain
                return action
        return False


class BudgetBudget(models.Model):
    """The Budget Performance report from a budget."""
    _inherit = 'budget.budget'

    def action_open_performance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client', 'tag': 'kit_dynamic_report',
            'name': _("Budget Performance"),
            'params': {'model': 'account.dynamic.report.budget', 'options': {
                'company_id': self.company_id.id, 'budget_ids': self.ids,
                'date_preset': 'custom', 'unfold_all': True,
                'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to)}},
        }
