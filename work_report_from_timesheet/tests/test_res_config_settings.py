# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee_cc_1 = cls.env['hr.employee'].create({
            'name': 'Timesheet CC Employee 1',
            'work_email': 'timesheet.cc.1@example.com',
        })
        cls.employee_cc_2 = cls.env['hr.employee'].create({
            'name': 'Timesheet CC Employee 2',
            'work_email': 'timesheet.cc.2@example.com',
        })

    def test_set_values_stores_cc_employee_ids(self):
        settings = self.env['res.config.settings'].create({
            'employee_ids': [
                (6, 0, [self.employee_cc_1.id, self.employee_cc_2.id]),
            ],
        })

        settings.set_values()

        params = self.env['ir.config_parameter'].sudo()
        employee_ids = params.get_str(
            'work_report_from_timesheet.employee_ids'
        )
        self.assertEqual(
            employee_ids,
            str([self.employee_cc_1.id, self.employee_cc_2.id])
        )

    def test_get_values_loads_cc_employee_ids(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_str(
            'work_report_from_timesheet.employee_ids',
            str([self.employee_cc_1.id, self.employee_cc_2.id]),
        )

        values = self.env['res.config.settings'].get_values()

        self.assertEqual(values['employee_ids'], [
            (6, 0, [self.employee_cc_1.id, self.employee_cc_2.id]),
        ])

    def test_get_values_returns_false_without_cc_configuration(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_str(
            'work_report_from_timesheet.employee_ids',
            '',
        )

        values = self.env['res.config.settings'].get_values()

        self.assertFalse(values['employee_ids'])
