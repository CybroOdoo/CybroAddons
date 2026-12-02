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
from datetime import datetime
from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    """This model inherit Account analytic line."""
    _inherit = 'account.analytic.line'

    status = fields.Selection([('ongoing', 'Ongoing'),
                               ('completed', 'Completed')], string='Status',
                              default='ongoing', help='Status of task.')

    @api.model_create_multi
    def create(self, vals_list):
        """Generate work report on creating record."""
        records = super(
            AccountAnalyticLine,
            self.with_context(work_report_from_timesheet_skip_report=True),
        ).create(vals_list).with_env(self.env)
        if records and not self.env.context.get(
            'work_report_from_timesheet_skip_report'
        ):
            records._send_task_work_report_if_enabled()
        return records

    def write(self, values):
        """Generate work report on updating record."""
        result = super(
            AccountAnalyticLine,
            self.with_context(work_report_from_timesheet_skip_report=True),
        ).write(values)
        if self and not self.env.context.get(
            'work_report_from_timesheet_skip_report'
        ):
            self._send_task_work_report_if_enabled()
        return result

    def _send_task_work_report_if_enabled(self):
        """Send task work report when task-based reporting is enabled."""
        params = self.env['ir.config_parameter'].sudo()
        is_generate_work_report = params.get_bool(
            'work_report_from_timesheet.is_generate_work_report'
        )
        report_method = params.get_str(
            'work_report_from_timesheet.report_method'
        )
        if is_generate_work_report and report_method == 'task_report':
            self._send_daily_task_report()

    def _send_daily_task_report(self):
        """Work report for each task will be generated and sent to the
        employee that chosen in timesheet settings."""
        params = self.env['ir.config_parameter'].sudo()
        manager_id = params.get_int('work_report_from_timesheet.employee_id')
        cc_employees_str = params.get_str(
            'work_report_from_timesheet.employee_ids'
        )
        cc_employees = (
            literal_eval(cc_employees_str) if cc_employees_str else []
        )
        manager = self.env['hr.employee'].browse(
            manager_id) if manager_id else self.env['hr.employee']
        template_id = self.env.ref('work_report_from_timesheet.'
                                   'email_template_work_report_from_timesheet')
        for rec in self:
            email_vals = {
                'message_type': 'notification',
                'is_notification': True,
                'email_to': manager.work_email if manager else False,
                'email_cc': ", ".join(
                    [self.env['hr.employee'].browse(cc).work_email for cc in
                     cc_employees]),
                'email_from': rec.employee_id.work_email,
                "model": 'account.analytic.line',
                "res_id": rec.id}
            template_id.sudo().send_mail(rec.id, force_send=True,
                                         email_values=email_vals)

    def send_employee_daily_work_report(self):
        """A daily work report for all employees will be sent."""
        params = self.env['ir.config_parameter'].sudo()
        is_generate_work_report = params.get_bool(
            'work_report_from_timesheet.is_generate_work_report'
        )
        report_method = params.get_str(
            'work_report_from_timesheet.report_method'
        )
        if is_generate_work_report and report_method == 'daily_report':
            manager_id = params.get_int(
                'work_report_from_timesheet.employee_id'
            )
            cc_employees_str = params.get_str(
                'work_report_from_timesheet.employee_ids'
            )
            cc_employees = (
                literal_eval(cc_employees_str) if cc_employees_str else []
            )
            manager = self.env['hr.employee'].browse(
                manager_id) if manager_id else self.env['hr.employee']
            template_id = self.env.ref(
                'work_report_from_timesheet.'
                'email_template_daily_report_from_timesheet'
            )
            email_vals = {
                'message_type': 'notification',
                'is_notification': True,
                'email_to': manager.work_email if manager else False,
                'email_cc': ", ".join(
                    [self.env['hr.employee'].browse(cc).work_email for cc in
                     cc_employees]),
                'model': 'account.analytic.line'}
            timesheet = self.env['account.analytic.line'].search(
                [('date', '=', datetime.today().date())])
            employees = list(timesheet.employee_id)
            for employee in employees:
                # pylint: disable=cell-var-from-loop
                data = timesheet.filtered(
                    lambda emp: emp.employee_id.id == employee.id
                )
                date_str = datetime.today().date().strftime('%b-%d-%Y')
                email_vals['email_from'] = employee.work_email
                email_vals['subject'] = (
                    f"Daily work report_{date_str}_{employee.name}"
                )
                res_id = [rec.id for rec in data]
                if res_id:
                    template_id.with_context(data=data).send_mail(
                        res_id=res_id[0],
                        email_values=email_vals,
                        force_send=True
                    )
