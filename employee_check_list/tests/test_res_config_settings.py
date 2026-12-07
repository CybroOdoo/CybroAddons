#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
#############################################################################
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):
    """Test suite for Employee Checklist settings."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Config Employee',
        })

    def test_res_config_settings(self):
        """Test enabling and disabling checklist in Kanban via settings."""
        # Test enabling checklist
        settings = self.env['res.config.settings'].create({
            'enable_checklist': True,
        })
        settings.set_values()

        # Check if parameter is saved
        param = self.env['ir.config_parameter'].sudo().get_bool(
            'employee_check_list.enable_checklist',
        )
        self.assertTrue(param)

        # Check if employee field reflects enabled state
        self.assertTrue(self.employee.check_list_enable)

        # Test disabling checklist
        settings = self.env['res.config.settings'].create({
            'enable_checklist': False,
        })
        settings.set_values()

        # Check if parameter is disabled
        param = self.env['ir.config_parameter'].sudo().get_bool(
            'employee_check_list.enable_checklist',
        )
        self.assertFalse(param)
        self.employee.invalidate_recordset(['check_list_enable'])
        self.assertFalse(self.employee.check_list_enable)

        # Check if employee field reflects disabled state
        self.assertFalse(self.employee.check_list_enable)
