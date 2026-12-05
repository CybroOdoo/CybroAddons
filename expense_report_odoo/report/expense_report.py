# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from collections import defaultdict

from odoo import models
from odoo.tools.translate import _
from odoo.exceptions import UserError
from odoo.tools import format_amount


class ExpenseReport(models.AbstractModel):
    _name = 'report.expense_report_odoo.report_expense_report_details'
    _description = 'Employee Expense Report'

    def _get_report_values(self, docids, data=None):
        wizard = self.env['expense.report.filter'].browse(docids).exists()
        if len(wizard) != 1:
            raise UserError(_("Open the Expense Report wizard to generate this report."))

        expenses_by_employee = wizard._get_expenses().grouped('employee_id')
        sections = []
        for employee, expenses in expenses_by_employee.items():
            totals = defaultdict(float)
            for expense in expenses:
                totals[expense.company_currency_id] += expense.total_amount
            sections.append({
                'employee': self.env['hr.employee.public'].browse(employee.id),
                'expenses': expenses,
                'totals': [
                    format_amount(self.env, amount, currency)
                    for currency, amount in totals.items()
                ],
            })

        return {
            'doc_ids': wizard.ids,
            'doc_model': wizard._name,
            'docs': wizard,
            'sections': sections,
        }
