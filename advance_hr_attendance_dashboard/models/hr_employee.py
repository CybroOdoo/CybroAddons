# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Chaithanya KP(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
###############################################################################
import pandas
from datetime import date, timedelta
from odoo import api, fields, models
from odoo.tools import date_utils


class HrEmployee(models.Model):
    """This module extends the 'hr.employee' model of  Odoo Employees Module.
     It adds a new method called 'get_employee_leave_data', which is used to
     retrieve data for the dashboard."""
    _inherit = 'hr.employee'
    _check_company_auto = True

    @api.model
    def get_employee_leave_data(self, option):
        """Returns data to the dashboard"""
        employee_data = []
        # The marks are stored as config parameters (config_parameter fields);
        # transient res.config.settings records are not readable by
        # attendance users and get vacuumed.
        ICP = self.env['ir.config_parameter'].sudo()
        present_rec = ICP.search([('key', '=', 'advance_hr_attendance_dashboard.present')], limit=1)
        present_mark = present_rec.value if present_rec else False
        absent_rec = ICP.search([('key', '=', 'advance_hr_attendance_dashboard.absent')], limit=1)
        absent_mark = absent_rec.value if absent_rec else False
        dates = False
        if option == 'this_week':
            dates = pandas.date_range(
                date_utils.start_of(fields.Date.today(), 'week'),
                date_utils.end_of(fields.Date.today(), 'week')
                - timedelta(
                    days=0),
                freq='d').strftime(
                "%Y-%m-%d").tolist()
        elif option == 'this_month':
            dates = pandas.date_range(
                date_utils.start_of(fields.Date.today(), 'month'),
                date_utils.end_of(fields.Date.today(), 'month')
                - timedelta(
                    days=0),
                freq='d').strftime(
                "%Y-%m-%d").tolist()
        elif option == 'last_15_days':
            dates = [str(date.today() - timedelta(days=day))
                     for day in range(15)]

        # Companies selected in the company switcher (sent in the RPC context)
        allowed_company_ids = self.env.companies.ids
        for employee in self.env['hr.employee'].search(
                [('company_id', 'in', allowed_company_ids)]):
            leave_data = []
            employee_present_dates = []
            employee_leave_dates = []
            total_absent_count = 0
            all_leave_rec = [{
                'id': leave.id,
                'employee_id': leave.employee_id.id,
                'request_date_from': leave.request_date_from,
                'request_date_to': leave.request_date_to,
                'leave_code': leave.work_entry_type_id.leave_code,
                'color': leave.work_entry_type_id.color,
            } for leave in self.env['hr.leave'].sudo().search([
                ('state', '=', 'validate'),
                ('employee_id', '=', employee.id)])]
            for leave in all_leave_rec:
                leave_dates = pandas.date_range(
                    leave.get('request_date_from'),
                    leave.get('request_date_to') - timedelta(
                        days=0),
                    freq='d').strftime(
                    "%Y-%m-%d").tolist()
                leave_dates.insert(0, leave.get('leave_code'))
                leave_dates.insert(1, leave.get('color'))
                for leave_date in leave_dates:
                    if leave_date in dates:
                        employee_leave_dates.append(
                            leave_date
                        )
            for employee_check_in in employee.attendance_ids:
                employee_present_dates.append(
                    str(employee_check_in.check_in.date()))
            for leave_date in dates:
                color = "#ffffff"
                if leave_date in employee_present_dates:
                    state = present_mark or None
                else:
                    state = absent_mark or None
                if leave_date in employee_leave_dates:
                    state = leave_dates[0]
                    color = "#F06050" if leave_dates[1] == 1 \
                        else "#F4A460" if leave_dates[1] == 2 \
                        else "#F7CD1F" if leave_dates[1] == 3 \
                        else "#6CC1ED" if leave_dates[1] == 4 \
                        else "#814968" if leave_dates[1] == 5 \
                        else "#EB7E7F" if leave_dates[1] == 6 \
                        else "#2C8397" if leave_dates[1] == 7 \
                        else "#475577" if leave_dates[1] == 8 \
                        else "#D6145F" if leave_dates[1] == 9 \
                        else "#30C381" if leave_dates[1] == 10 \
                        else "#9365B8" if leave_dates[1] == 11 \
                        else "#ffffff"
                    total_absent_count += 1
                leave_data.append({
                    'id': employee.id,
                    'leave_date': leave_date,
                    'state': state,
                    'color': color
                })
            employee_data.append({
                'id': employee.id,
                'name': employee.name,
                'leave_data': leave_data[::-1],
                'total_absent_count': total_absent_count
            })
        return {
            'employee_data': employee_data,
            'filtered_duration_dates': dates[::-1]
        }
