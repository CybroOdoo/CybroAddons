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

from odoo import Command, fields, models
from odoo.tools.translate import _
from odoo.exceptions import ValidationError


class ExpenseReportFilter(models.TransientModel):
    _name = 'expense.report.filter'
    _description = 'Expense Report Wizard'

    from_date = fields.Date(string='Start Date',
                            help="The start date for the expense period")
    to_date = fields.Date(string='End Date',
                          help="The end date for the expense period")
    employee_name_ids = fields.Many2many(
        # Public and private employee records share IDs. Keep existing links.
        'hr.employee.public', 'expense_report_filter_hr_employee_rel',
        'expense_report_filter_id', 'hr_employee_id', string="Employee Name",
        default=lambda self: [
            Command.link(self.env.user.employee_id.id)
        ] if self.env.user.employee_id else [],
        help="The employees associated with the expenses",
    )
    state = fields.Selection(
        selection=lambda self: self.env['hr.expense']._fields[
            'state'
        ]._description_selection(self.env),
        string='Status', copy=False, default='draft',
        help="The current status of the expense report",
    )

    def _check_date_range(self):
        self.ensure_one()
        if self.from_date and self.to_date and self.to_date < self.from_date:
            raise ValidationError(_("End date cannot be before start date"))

    def _get_expenses(self):
        self.ensure_one()
        self.check_access('read')
        self._check_date_range()
        domain = []
        if self.from_date:
            domain.append(('date', '>=', self.from_date))
        if self.to_date:
            domain.append(('date', '<=', self.to_date))
        if self.state:
            state = {'reported': 'draft', 'done': 'paid'}.get(
                self.state, self.state
            )
            domain.append(('state', '=', state))
        if not self.env.user.has_group('hr_expense.group_hr_expense_manager'):
            domain.append(('employee_id.user_id', '=', self.env.uid))
        if self.employee_name_ids:
            domain.append(('employee_id', 'in', self.employee_name_ids.ids))
        return self.env['hr.expense'].search(domain, order='date, id')

    def action_expense_report(self):
        """Generate the PDF using the saved wizard filters."""
        self._check_date_range()
        return self.env.ref(
            'expense_report_odoo.action_expense_request_report'
        ).report_action(self)
