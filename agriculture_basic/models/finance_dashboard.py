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
from odoo.exceptions import AccessError
from odoo.tools.misc import format_date

UNIT_LIMIT = 10


class AgricultureFinanceDashboard(models.AbstractModel):
    """#67 Cost, revenue and profit of the crop cycles and livestock batches."""
    _name = 'agriculture.finance.dashboard'
    _inherit = ['agriculture.dashboard.mixin']
    _description = 'Finance Dashboard'

    @api.readonly
    @api.model
    def get_data(self, **filters):
        if not self.env.user.has_group('agriculture_basic.group_agri_manager'):
            raise AccessError(self.env._("Only a Farm Manager can open the Finance dashboard."))
        scope = self._get_scope(**filters)
        accounts = self._get_analytic_accounts(scope)
        domain = self.env['account.analytic.line']._agri_account_domain(accounts) + self._get_period_domain(scope)
        cost, revenue = self._read_totals(domain)
        return {
            **self._get_filter_data(scope),
            'cost': cost,
            'revenue': revenue,
            'profit': revenue - cost,
            'margin': 100.0 * (revenue - cost) / revenue if revenue else False,
            'categories': self._get_categories(domain),
            'timeline': self._get_timeline(domain, scope['period']),
            'units': self._get_units(domain, accounts),
        }

    def _read_analytic(self, domain, groupby):
        # sudo: only the lines of the crop cycles and batches the user can see are read
        return self.env['account.analytic.line'].sudo()._read_group(
            domain, groupby, ['agri_cost:sum', 'agri_revenue:sum'])

    def _read_totals(self, domain):
        cost, revenue = self._read_analytic(domain, [])[0]
        return cost or 0.0, revenue or 0.0

    def _get_categories(self, domain):
        labels = dict(self.env['account.analytic.line']._fields['agri_category']._description_selection(self.env))
        rows = [{
            'key': category or 'none',
            'label': labels.get(category) or self.env._("Not categorised"),
            'amount': cost,
        } for category, cost, _revenue in self._read_analytic(domain, ['agri_category']) if cost]
        return sorted(rows, key=lambda row: -row['amount'])

    def _get_timeline(self, domain, period):
        """Cost and revenue month by month, or year by year when every date is shown."""
        start, end = period['start'], period['end']
        if period['key'] == 'month':
            return []
        granularity = 'month' if start else 'year'
        found = {fields.Date.to_date(date): (cost, revenue) for date, cost, revenue
                 in self._read_analytic(domain, [f'date:{granularity}'])}
        if not found:
            return []
        dates, date, last = [], start or min(found), end or max(found)
        while date <= last:
            dates.append(date)
            date = fields.Date.add(date, **{f'{granularity}s': 1})
        return [{
            'key': fields.Date.to_string(date),
            'label': format_date(self.env, date, date_format='MMM' if start else 'yyyy'),
            'cost': found.get(date, (0.0, 0.0))[0],
            'revenue': found.get(date, (0.0, 0.0))[1],
        } for date in dates]

    def _get_units(self, domain, accounts):
        """The crop cycles and batches with the largest profit or loss."""
        rows = [{
            'id': account.id,
            'name': account.name,
            'cost': cost,
            'revenue': revenue,
            'profit': revenue - cost,
        } for account, cost, revenue in self._read_analytic(domain, ['agri_unit_account_id'])
            if account in accounts and (cost or revenue)]
        rows.sort(key=lambda row: -abs(row['profit']))
        return {'count': len(rows), 'lines': rows[:UNIT_LIMIT]}
