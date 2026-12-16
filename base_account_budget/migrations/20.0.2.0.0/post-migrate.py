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
"""Budgets 20.0.2.0.0: old states, signs and paid dates carried
over to the new model.

- States: Confirmed and Validated become Approved, Done becomes Closed.
- Budgetary positions get their type from their accounts: Revenue when
  most of them are income accounts, Expense otherwise.
- Planned amounts were entered negative for costs; they are now positive
  for every position (the type gives the sign).
- A line's old "Paid Date" becomes the phasing "At a date" on that date.
"""
import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def _column_exists(cr, table, column):
    cr.execute("SELECT 1 FROM information_schema.columns "
               "WHERE table_name = %s AND column_name = %s", (table, column))
    return bool(cr.fetchone())


def migrate_budget_data(env):
    """Carry the budgets over; returns a dict of counts (for the log)."""
    cr = env.cr
    counts = {}
    cr.execute("UPDATE budget_budget SET state = 'approved' "
               "WHERE state IN ('confirm', 'validate')")
    counts['approved'] = cr.rowcount
    cr.execute("UPDATE budget_budget SET state = 'closed' WHERE state = 'done'")
    counts['closed'] = cr.rowcount
    revenue = env['account.budget.post']
    for position in env['account.budget.post'].with_context(active_test=False).search([]):
        groups = position.account_ids.mapped('internal_group')
        if groups and groups.count('income') * 2 > len(groups):
            revenue |= position
    if revenue:
        cr.execute("UPDATE account_budget_post SET position_type = 'revenue' "
                   "WHERE id IN %s", (tuple(revenue.ids),))
    counts['revenue_positions'] = len(revenue)
    cr.execute("UPDATE budget_lines SET planned_amount = -planned_amount "
               "WHERE planned_amount < 0")
    counts['signs_flipped'] = cr.rowcount
    if _column_exists(cr, 'budget_lines', 'paid_date'):
        cr.execute("UPDATE budget_lines SET phasing_method = 'date', "
                   "phasing_date = paid_date WHERE paid_date IS NOT NULL")
        counts['phased_at_date'] = cr.rowcount
    env.invalidate_all()
    return counts


def migrate(cr, version):
    if not version:
        return
    counts = migrate_budget_data(api.Environment(cr, SUPERUSER_ID, {}))
    _logger.info("Budgets carried over to 20.0.2.0.0: %s", counts)
