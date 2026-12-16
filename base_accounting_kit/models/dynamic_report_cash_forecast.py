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
from collections import defaultdict
from datetime import timedelta


from odoo import _, fields, models
from odoo.tools import date_utils, format_amount, format_date

from .report_company import get_report_branches

# Rows of the forecast: (id, direction, label key)
SOURCES = (('invoices', 'in'), ('recurring', 'in'), ('planned', 'in'),
           ('bills', 'out'), ('recurring', 'out'), ('planned', 'out'))
OVERDUE = 'overdue'


class DynamicCashForecast(models.AbstractModel):
    """Cash Forecast: the cash expected week by week or month by
    month from a start date. Opening cash (bank and cash accounts, as the
    Cash Flow Statement); cash in from open customer items by due date,
    coming recurring invoices and planned receipts; cash out from open
    vendor items, recurring bills, recurring entries paid from a cash
    account and planned payments; closing cash per period, with a notice
    when it drops below the minimum cash."""
    _name = 'account.dynamic.report.cash_forecast'
    _inherit = 'account.dynamic.report'
    _description = 'Cash Forecast'

    _filters = ('date', 'target_move')
    _date_mode = 'single'

    def _report_title(self):
        return _("Cash Forecast")

    def _option_defs(self):
        return [
            {'key': 'period_type', 'label': _("Columns"), 'type': 'select',
             'default': 'week', 'values': {'week': _("Weeks"), 'month': _("Months")}},
            {'key': 'period_count', 'label': _("Number of Periods"), 'type': 'number',
             'default': 13, 'min': 4, 'max': 26},
            {'key': 'overdue', 'label': _("Overdue Items"), 'type': 'select',
             'default': 'first',
             'values': {'first': _("In the first period"),
                        'column': _("In an Overdue column"),
                        'exclude': _("Left out")}},
            {'key': 'outstanding_as_cash',
             'label': _("Payments not yet on a statement count as cash"),
             'type': 'bool', 'default': False},
            {'key': 'minimum_cash', 'label': _("Minimum Cash"), 'type': 'number',
             'default': 0, 'min': 0, 'max': 10 ** 12},
        ]

    # ------------------------------------------------------------------
    # Periods
    # ------------------------------------------------------------------
    def _periods(self, options):
        """``[(key, date_from, date_to, label)]``: the Overdue column when
        asked, then the weeks (7 days from the start date) or the months
        (the first one from the start date)."""
        start = options['date_to']
        periods = []
        if options['overdue'] == 'column':
            periods.append((OVERDUE, False, start - timedelta(days=1), _("Overdue")))
        day = start
        for _i in range(options['period_count']):
            if options['period_type'] == 'week':
                stop = day + timedelta(days=6)
                label = _("Week of %s", format_date(self.env, day, date_format='d MMM'))
            else:
                stop = date_utils.end_of(day, 'month')
                label = format_date(self.env, day, date_format='MMM yyyy')
            periods.append((len(periods), day, stop, label))
            day = stop + timedelta(days=1)
        return periods

    def _period_of(self, options, periods, date):
        """Key of the period of ``date``, or None (after the horizon, or an
        overdue item left out)."""
        start = options['date_to']
        if date < start:
            if options['overdue'] == 'first':
                return next(p[0] for p in periods if p[0] != OVERDUE)
            return OVERDUE if options['overdue'] == 'column' else None
        return next((p[0] for p in periods if p[1] and p[1] <= date <= p[2]), None)

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------
    def _companies(self, options):
        return get_report_branches(self.env['res.company'].browse(options['company_id']))

    def _cash_accounts(self, options):
        return self.env['account.dynamic.report.cash_flow']._cash_accounts(options)

    def _opening_cash(self, options):
        """Cash in the bank and cash accounts at the end of the start date
        (what came in or went out that day is already there)."""
        Line = self.env['account.move.line']
        domain = [('account_id', 'in', self._cash_accounts(options).ids),
                  ('company_id', 'in', self._companies(options).ids),
                  ('parent_state', 'in', self._states(options)),
                  ('date', '<=', options['date_to'])]
        return Line._read_group(domain, [], ['balance:sum'])[0][0] or 0.0

    def _open_items(self, options):
        """Open receivable / payable items: ``[(source, key, label, date,
        amount)]`` with the open amount (signed: + in, - out)."""
        items = self.env['account.move.line'].search([
            ('company_id', 'in', self._companies(options).ids),
            ('account_id.account_type', 'in', ('asset_receivable', 'liability_payable')),
            ('parent_state', 'in', self._states(options)),
            ('reconciled', '=', False), ('amount_residual', '!=', 0)])
        result = []
        for item in items:
            source = 'invoices' if item.account_id.account_type == 'asset_receivable' else 'bills'
            partner = item.partner_id.commercial_partner_id
            result.append((source, 'partner_%s_%s' % (source, partner.id),
                           partner.display_name or _("No partner"),
                           item.date_maturity or item.date, item.amount_residual))
        return result

    @staticmethod
    def _due_date(term, date):
        """Due date of an invoice dated ``date`` under ``term`` (its last
        instalment), or ``date``."""
        if not term or not term.line_ids:
            return date
        return max(line._get_due_date(date) for line in term.line_ids)

    def _recurring_invoices(self, options, horizon):
        """Coming invoices of the running recurring invoices up to the
        horizon, at their total with taxes, on their due date."""
        company = self.env['res.company'].browse(options['company_id'])
        result = []
        if not self.env['account.recurring.invoice'].has_access('read'):
            return result
        for rec in self.env['account.recurring.invoice'].search([
                ('state', '=', 'running'), ('company_id', 'in', self._companies(options).ids)]):
            sign = 1 if rec.move_type in ('out_invoice', 'in_refund') else -1
            total = 0.0
            for line in rec.line_ids:
                taxes = line.tax_ids.compute_all(
                    line.price_unit, rec.currency_id, line.quantity, line.product_id, rec.partner_id)
                total += taxes['total_included']
            total = rec.currency_id._convert(total, company.currency_id, company,
                                             fields.Date.context_today(self))
            customer = rec.move_type in ('out_invoice', 'out_refund')
            term = rec.partner_id.property_payment_term_id if customer \
                else rec.partner_id.property_supplier_payment_term_id
            date = rec.date_next or rec.date_start
            while date and date <= horizon and (not rec.date_end or date <= rec.date_end):
                result.append(('recurring', 'rec_invoice_%s' % rec.id, rec.name,
                               self._due_date(term, date), sign * total))
                date = rec._next_date(date)
        return result

    def _recurring_entries(self, options, horizon):
        """Coming entries of the running recurring entry templates with a
        cash account on one side (debit: cash in, credit: cash out)."""
        cash = self._cash_accounts(options)
        result = []
        if not self.env['account.recurring.payments'].has_access('read'):
            return result
        for rec in self.env['account.recurring.payments'].search([
                ('state', '=', 'running'), ('company_id', 'in', self._companies(options).ids)]):
            if rec.debit_account in cash:
                sign = 1
            elif rec.credit_account in cash:
                sign = -1
            else:
                continue
            if not rec.next_date:
                continue
            for date in rec._schedule(horizon, since=rec.next_date):
                result.append(('recurring', 'rec_entry_%s' % rec.id, rec.name,
                               date, sign * rec.amount))
        return result

    def _planned(self, options, horizon):
        result = []
        for plan in self.env['account.cash.plan.line'].search([
                ('company_id', 'in', self._companies(options).ids)]):
            for date in plan._dates():
                if date <= horizon:
                    result.append(('planned', 'plan_%s' % plan.id, plan.name, date, plan.amount))
        return result

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------
    def _figures(self, options):
        """Amounts per row and period: ``{'opening', 'rows': {(source,
        direction): {period: amount}}, 'children': {(source, direction):
        {key: (label, {period: amount})}}, 'periods'}``."""
        periods = self._periods(options)
        horizon = periods[-1][2]
        movements = self._open_items(options) + self._recurring_invoices(options, horizon) \
            + self._recurring_entries(options, horizon) + self._planned(options, horizon)
        rows = defaultdict(lambda: defaultdict(float))
        children = defaultdict(dict)
        for source, key, label, date, amount in movements:
            period = self._period_of(options, periods, date)
            if period is None or not amount:
                continue
            if source in ('invoices', 'bills'):
                direction = 'in' if source == 'invoices' else 'out'
            else:
                direction = 'in' if amount > 0 else 'out'
            rows[(source, direction)][period] += amount
            child = children[(source, direction)].setdefault(key, (label, defaultdict(float)))
            child[1][period] += amount
        return {'opening': self._opening_cash(options), 'rows': rows,
                'children': children, 'periods': periods}

    @staticmethod
    def _chain(figures):
        """Opening, net and closing per period, each closing the next
        opening: ``{period: (opening, net, closing)}``."""
        result, opening = {}, figures['opening']
        for period in figures['periods']:
            key = period[0]
            net = sum(values.get(key, 0.0) for values in figures['rows'].values())
            result[key] = (opening, net, opening + net)
            opening += net
        return result

    def _columns(self, options):
        return [{'name': label, 'type': 'monetary'} for _k, _f, _t, label in self._periods(options)] \
            + [{'name': _("Total"), 'type': 'monetary'}]

    @staticmethod
    def _flow_columns(figures, values):
        amounts = [values.get(p[0], 0.0) for p in figures['periods']]
        return amounts + [sum(amounts)]

    def _labels(self):
        return {('invoices', 'in'): _("Customer Invoices"),
                ('recurring', 'in'): _("Recurring Invoices and Entries"),
                ('planned', 'in'): _("Planned Receipts"),
                ('bills', 'out'): _("Vendor Bills"),
                ('recurring', 'out'): _("Recurring Bills and Entries"),
                ('planned', 'out'): _("Planned Payments")}

    def _lines(self, options):
        figures = self._figures(options)
        chain = self._chain(figures)
        keys = [p[0] for p in figures['periods']]
        cols = len(keys) + 1
        labels = self._labels()
        lines = [{'id': 'opening', 'name': _("Opening Cash"), 'level': 0, 'class': 'section',
                  'columns': [chain[k][0] for k in keys] + [chain[keys[0]][0]]}]
        for direction, title in (('in', _("Cash In")), ('out', _("Cash Out"))):
            lines.append({'id': 'heading_%s' % direction, 'name': title, 'level': 0,
                          'class': 'main', 'columns': [''] * cols})
            total = defaultdict(float)
            for source, row_direction in SOURCES:
                if row_direction != direction:
                    continue
                values = figures['rows'].get((source, direction), {})
                for key, amount in values.items():
                    total[key] += amount
                lines.append({
                    'id': '%s_%s' % (source, direction), 'name': labels[(source, direction)],
                    'level': 1, 'unfoldable': bool(figures['children'].get((source, direction))),
                    'columns': self._flow_columns(figures, values)})
            lines.append({'id': 'total_%s' % direction, 'name': _("Total %s", title), 'level': 1,
                          'columns': self._flow_columns(figures, total)})
        lines.append({'id': 'net', 'name': _("Net Cash Flow"), 'level': 0, 'class': 'section',
                      'columns': [chain[k][1] for k in keys] + [sum(chain[k][1] for k in keys)]})
        lines.append({'id': 'closing', 'name': _("Closing Cash"), 'level': 0, 'class': 'total',
                      'columns': [chain[k][2] for k in keys] + [chain[keys[-1]][2]]})
        return lines

    def _child_lines(self, options, line_id):
        return self._child_lines_many(options, [line_id]).get(line_id, [])

    def _child_lines_many(self, options, line_ids):
        wanted = [line_id for line_id in line_ids
                  if tuple(line_id.split('_', 1)) in SOURCES]
        figures = self._figures(options) if wanted else None
        result = {}
        for line_id in line_ids:
            if line_id not in wanted:
                result[line_id] = []
                continue
            children = figures['children'].get(tuple(line_id.split('_', 1)), {})
            result[line_id] = [{
                'id': key, 'name': label, 'level': 2, 'parent_id': line_id,
                'columns': self._flow_columns(figures, values),
            } for key, (label, values) in sorted(children.items(), key=lambda c: c[1][0])]
        return result

    def _first_shortfall(self, options):
        """``(label, closing)`` of the first period whose closing cash is
        below the minimum cash, or None."""
        figures = self._figures(options)
        currency = self.env['res.company'].browse(options['company_id']).currency_id
        chain = self._chain(figures)
        for key, _date_from, _date_to, label in figures['periods']:
            if currency.compare_amounts(chain[key][2], options['minimum_cash']) < 0:
                return label, chain[key][2]
        return None

    def _report_notice(self, options):
        shortfall = self._first_shortfall(options)
        if not shortfall:
            return False
        company = self.env['res.company'].browse(options['company_id'])
        return _("Cash goes below %(minimum)s in %(period)s (closing cash %(amount)s).",
                 minimum=format_amount(self.env, options['minimum_cash'], company.currency_id),
                 period=shortfall[0],
                 amount=format_amount(self.env, shortfall[1], company.currency_id))

    def _kit_heading(self, options, company):
        long_date = format_date(self.env, options['date_to'], date_format='d MMMM yyyy')
        return {'period': _("From %(date)s, by week", date=long_date)
                if options['period_type'] == 'week'
                else _("From %(date)s, by month", date=long_date)}

    def _line_action(self, options, line_id):
        """A partner opens its open items; a recurring row its template; a
        planned row its record."""
        if line_id.startswith('partner_'):
            _p, source, partner_id = line_id.split('_')
            account_type = 'asset_receivable' if source == 'invoices' else 'liability_payable'
            action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_moves_all')
            action.update({
                'domain': [('partner_id', 'child_of', int(partner_id) or []),
                           ('account_id.account_type', '=', account_type),
                           ('reconciled', '=', False), ('amount_residual', '!=', 0),
                           ('company_id', 'in', self._companies(options).ids),
                           ('parent_state', 'in', self._states(options))],
                'context': {'search_default_posted': 0}})
            return action
        models_by_prefix = {'rec_invoice_': 'account.recurring.invoice',
                            'rec_entry_': 'account.recurring.payments',
                            'plan_': 'account.cash.plan.line'}
        for prefix, model in models_by_prefix.items():
            if line_id.startswith(prefix):
                record = self.env[model].browse(int(line_id[len(prefix):])).exists()
                return record and {'type': 'ir.actions.act_window', 'res_model': model,
                                   'res_id': record.id, 'views': [(False, 'form')]}
        return False
