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
from dateutil.relativedelta import relativedelta

from odoo import _, models
from odoo.tools import SQL, date_utils, format_date

from .report_company import get_report_branches

DSO_MONTHS = 3


class DynamicReceivablesKpi(models.AbstractModel):
    """Receivables KPIs: month by month up to the chosen date, the
    customer receivables at month end, the part overdue, credit sales, days
    of sales outstanding, money collected and the average days late of the
    invoices paid that month. Screen, PDF, Excel and CSV come from the
    report engine."""
    _name = 'account.dynamic.report.receivables_kpi'
    _inherit = 'account.dynamic.report'
    _description = 'Receivables KPIs'

    _filters = ('date',)
    _date_mode = 'single'

    def _report_title(self):
        return _("Receivables KPIs")

    def _option_defs(self):
        return [{'key': 'period_count', 'label': _("Number of Months"), 'type': 'number',
                 'default': 12, 'min': 3, 'max': 24}]

    def _companies(self, options):
        return get_report_branches(self.env['res.company'].browse(options['company_id']))

    def _months(self, options):
        """[(first day, last day)] of the months, oldest first, the last one
        being the month of the chosen date (cut at that date)."""
        end = options['date_to']
        months = []
        for back in range(options['period_count'] - 1, -1, -1):
            first = date_utils.start_of(end - relativedelta(months=back), 'month')
            months.append((first, min(date_utils.end_of(first, 'month'), end)))
        return months

    def _columns(self, options):
        return [{'name': format_date(self.env, first, date_format='MMM yyyy'), 'type': 'monetary'}
                for first, _last in self._months(options)]

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------
    def _open_at(self, companies, day):
        """(receivables, overdue) of the customer invoices at the end of
        ``day``: the invoice amount less what was matched up to that day."""
        for model in ('account.move', 'account.move.line', 'account.partial.reconcile'):
            self.env[model].flush_model()
        self.env.cr.execute(SQL("""
            SELECT COALESCE(SUM(open_amount), 0),
                   COALESCE(SUM(open_amount) FILTER (WHERE due < %(day)s), 0)
              FROM (
                SELECT l.balance - COALESCE((
                           SELECT SUM(p.amount) FROM account_partial_reconcile p
                            WHERE p.debit_move_id = l.id AND p.max_date <= %(day)s), 0)
                       + COALESCE((
                           SELECT SUM(p.amount) FROM account_partial_reconcile p
                            WHERE p.credit_move_id = l.id AND p.max_date <= %(day)s), 0) AS open_amount,
                       COALESCE(l.date_maturity, m.invoice_date_due, m.date) AS due
                  FROM account_move_line l
                  JOIN account_move m ON m.id = l.move_id
                 WHERE m.move_type IN ('out_invoice', 'out_refund') AND m.state = 'posted'
                   AND l.display_type = 'payment_term' AND m.company_id = ANY(%(companies)s)
                   AND m.date <= %(day)s
              ) items
        """, day=day, companies=companies.ids))
        return self.env.cr.fetchone()

    def _credit_sales(self, companies, date_from, date_to):
        return self.env['account.move']._read_group([
            ('company_id', 'in', companies.ids), ('state', '=', 'posted'),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('invoice_date', '>=', date_from), ('invoice_date', '<=', date_to)],
            [], ['amount_total_signed:sum'])[0][0] or 0.0

    def _days_late(self, companies, date_from, date_to):
        """Average days late of the customer invoices whose last matching
        falls in the period (0 when paid on time), or None."""
        self.env.cr.execute(SQL("""
            SELECT AVG(GREATEST(paid_on - due, 0))
              FROM (
                SELECT m.invoice_date_due AS due, MAX(p.max_date) AS paid_on
                  FROM account_move m
                  JOIN account_move_line l ON l.move_id = m.id AND l.display_type = 'payment_term'
                  JOIN account_partial_reconcile p ON p.debit_move_id = l.id
                 WHERE m.move_type = 'out_invoice' AND m.state = 'posted'
                   AND m.payment_state IN ('paid', 'in_payment') AND m.invoice_date_due IS NOT NULL
                   AND m.company_id = ANY(%(companies)s)
              GROUP BY m.id
              ) paid
             WHERE paid_on BETWEEN %(date_from)s AND %(date_to)s
        """, companies=companies.ids, date_from=date_from, date_to=date_to))
        value = self.env.cr.fetchone()[0]
        return None if value is None else float(value)

    def _figures(self, options):
        companies = self._companies(options)
        Promise = self.env['account.payment.promise']
        rows = {key: [] for key in ('receivables', 'overdue', 'overdue_rate', 'sales', 'dso',
                                    'collected', 'days_late')}
        for first, last in self._months(options):
            receivables, overdue = self._open_at(companies, last)
            sales = self._credit_sales(companies, first, last)
            dso_from = date_utils.start_of(first - relativedelta(months=DSO_MONTHS - 1), 'month')
            dso_sales = self._credit_sales(companies, dso_from, last)
            days = (last - dso_from).days + 1
            rows['receivables'].append(receivables)
            rows['overdue'].append(overdue)
            rows['overdue_rate'].append(overdue * 100.0 / receivables if receivables else None)
            rows['sales'].append(sales)
            rows['dso'].append(receivables / dso_sales * days if dso_sales else None)
            rows['collected'].append(Promise._customer_receipts(companies, first, last)[0])
            rows['days_late'].append(self._days_late(companies, first, last))
        return rows

    def _lines(self, options):
        rows = self._figures(options)

        def text(values, unit):
            return ['' if value is None else unit % value for value in values]
        return [
            {'id': 'receivables', 'name': _("Receivables at Month End"), 'level': 0, 'columns': rows['receivables']},
            {'id': 'overdue', 'name': _("Overdue at Month End"), 'level': 1, 'columns': rows['overdue']},
            {'id': 'overdue_rate', 'name': _("Overdue (%)"), 'level': 1,
             'columns': text(rows['overdue_rate'], '%.0f %%')},
            {'id': 'sales', 'name': _("Credit Sales"), 'level': 0, 'columns': rows['sales']},
            {'id': 'dso', 'name': _("Days Sales Outstanding (last %s months of sales)", DSO_MONTHS), 'level': 1,
             'columns': text(rows['dso'], '%.0f')},
            {'id': 'collected', 'name': _("Collected"), 'level': 0, 'columns': rows['collected']},
            {'id': 'days_late', 'name': _("Average Days Late (paid that month)"), 'level': 1,
             'columns': text(rows['days_late'], '%.1f')},
        ]

    def _kit_heading(self, options, company):
        return {'period': _("%(count)s months to %(date)s", count=options['period_count'],
                            date=format_date(self.env, options['date_to'], date_format='d MMMM yyyy'))}
