# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#############################################################################
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, new_test_user



class TestExpenseReport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee_user = new_test_user(
            cls.env, login='expense_report_employee', groups='base.group_user',
        )
        cls.manager = new_test_user(
            cls.env, login='expense_report_manager',
            groups='base.group_user,hr_expense.group_hr_expense_manager',
        )
        cls.employee, cls.other_employee = cls.env['hr.employee'].create([
            {'name': 'Shared Test Name', 'user_id': cls.employee_user.id},
            {'name': 'Shared Test Name'},
        ])
        cls.expense, cls.other_expense, cls.older_expense = cls.env['hr.expense'].create([
            {
                'name': 'Employee taxi fare',
                'employee_id': cls.employee.id,
                'date': '2026-10-13',
                'total_amount_currency': 15,
            },
            {
                'name': 'Other employee train fare',
                'employee_id': cls.other_employee.id,
                'date': '2026-10-13',
                'total_amount_currency': 25,
            },
            {
                'name': 'Older taxi fare',
                'employee_id': cls.employee.id,
                'date': '2026-10-12',
                'total_amount_currency': 5,
            },
        ])
        cls.wizards = cls.env['expense.report.filter']
        cls.report = cls.env.ref('expense_report_odoo.action_expense_request_report')

    def test_batch_create_and_own_expenses(self):
        default, empty, other = self.wizards.with_user(self.employee_user).create([
            {},
            {'employee_name_ids': [Command.clear()]},
            {'employee_name_ids': [Command.set(self.other_employee.ids)]},
        ])
        self.assertEqual(default.employee_name_ids.ids, self.employee.ids)
        self.assertEqual(default._get_expenses().ids, (self.older_expense | self.expense).ids)
        self.assertEqual(empty._get_expenses(), default._get_expenses())
        self.assertFalse(other._get_expenses())
        html, _ = self.report.with_user(self.employee_user)._render_qweb_html(
            self.report.report_name, empty.ids,
        )
        self.assertIn(b'Employee taxi fare', html)
        self.assertNotIn(b'Other employee train fare', html)

    def test_report_separates_employees_with_same_name(self):
        wizard = self.wizards.with_user(self.manager).create({
            'employee_name_ids': [Command.clear()],
            'from_date': '2026-10-13',
            'to_date': '2026-10-13',
        })
        action = wizard.with_context(discard_logo_check=True).action_expense_report()
        self.assertEqual(action['report_name'], self.report.report_name)
        self.assertEqual(action['context']['active_ids'], wizard.ids)

        model = wizard.env[f'report.{self.report.report_name}']
        sections = model._get_report_values(wizard.ids)['sections']
        self.assertEqual(
            {section['employee'].id: section['expenses'].ids for section in sections},
            {self.employee.id: self.expense.ids, self.other_employee.id: self.other_expense.ids},
        )
        html, _ = self.report.with_user(self.manager)._render_qweb_html(
            self.report.report_name, wizard.ids,
        )
        self.assertEqual(html.count(b'Shared Test Name'), 4)
        self.assertEqual(html.count(b'Total Expense:'), 2)
        self.assertIn(b'Employee taxi fare', html)
        self.assertIn(b'Other employee train fare', html)
        self.assertNotIn(b'Older taxi fare', html)

    def test_status_with_no_matching_expenses_renders(self):
        wizard = self.wizards.with_user(self.employee_user).create({'state': 'paid'})
        html, _ = self.report.with_user(self.employee_user)._render_qweb_html(
            self.report.report_name, wizard.ids,
        )
        self.assertIn(b'No expenses match the selected filters.', html)
        self.assertNotIn(b'Total Expense:', html)
        self.assertTrue(self.report.paperformat_id)

    def test_invalid_date_range(self):
        wizard = self.wizards.with_user(self.employee_user).create({
            'from_date': '2026-10-14',
            'to_date': '2026-10-13',
        })
        with self.assertRaises(ValidationError):
            wizard.action_expense_report()
