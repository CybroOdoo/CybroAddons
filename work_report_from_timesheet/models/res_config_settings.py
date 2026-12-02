# -*- coding: utf-8 -*-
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
from ast import literal_eval
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """Inherit configuration settings."""
    _inherit = 'res.config.settings'

    is_generate_work_report = fields.Boolean(
        string="Generate work report",
        help="Generate work report on creating or updating timesheet.",
        config_parameter='work_report_from_timesheet.is_generate_work_report'
    )
    report_method = fields.Selection(
        [('task_report', 'Task Report'), ('daily_report', 'Daily Report')],
        default='task_report', string="Report method",
        config_parameter="work_report_from_timesheet.report_method",
        help='Task Report: Send task report on creating or updating '
             'timesheet.\nDaily Report: Send daily work report of each '
             'employee at end of the day.')
    employee_id = fields.Many2one(
        'hr.employee', string="Email to",
        help='Select employee to whom work report to be sent.',
        config_parameter='work_report_from_timesheet.employee_id'
    )
    employee_ids = fields.Many2many(
        comodel_name='hr.employee',
        string="Email CC",
        help='Select employee for cc of email.'
    )

    def set_values(self):
        """Inherit the set_values() method of class ResConfigSettings
         to save values."""
        params = self.env['ir.config_parameter'].sudo()
        params.set_str(
            'work_report_from_timesheet.employee_ids',
            str(self.employee_ids.ids)
        )
        return super().set_values()

    @api.model
    def get_values(self):
        """Inherit the get_values() method of class ResConfigSettings
         to get the values and update settings."""
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        email_cc = params.get_str('work_report_from_timesheet.employee_ids')
        res.update(
            employee_ids=[
                (6, 0, literal_eval(email_cc))] if email_cc else False)
        return res
