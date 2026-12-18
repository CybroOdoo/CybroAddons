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
from __future__ import annotations

import io
import json

import xlsxwriter

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

from ..models.hospital_report import REPORT_MODELS


class HospitalReportController(http.Controller):
    """The .xlsx download behind the hospital drill-down reports.

    The report screen can only hand the web client an action, so the
    spreadsheet is built here instead, in response to the act_url returned
    by ``hospital.report.action_export_xlsx``. The report type and filters
    arrive in the query string and the rows are rebuilt from them by
    ``get_print_data`` - the same call the screen and the PDF make, so the
    three always agree, and the manager/administrator check inside it runs
    again on the way in.
    """

    @http.route('/medico_hospital_management/report/xlsx', type='http', auth='user')
    def export_hospital_report_xlsx(self, report_type=None, filters=None, **kw):
        """Stream one drill-down report as an .xlsx file download."""
        if report_type not in REPORT_MODELS:
            return request.not_found()
        try:
            parsed_filters = json.loads(filters) if filters else {}
        except ValueError:
            return request.not_found()
        if not isinstance(parsed_filters, dict):
            return request.not_found()

        data = request.env['hospital.report'].get_print_data(report_type, parsed_filters)
        columns = data['columns']

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        # Excel forbids [ ] : * ? / \ in a sheet name, and the report labels
        # ("Billing / Revenue", ...) contain "/", so the key is used instead.
        sheet = workbook.add_worksheet(report_type.replace('_', ' ').title())

        title_format = workbook.add_format({'bold': True, 'font_size': 14})
        note_format = workbook.add_format({'italic': True})
        header_format = workbook.add_format({'bold': True, 'align': 'center', 'bottom': 1})
        date_format = workbook.add_format({'num_format': 'yyyy-mm-dd'})
        number_format = workbook.add_format({'num_format': '#,##0.00'})
        sheet.set_column(0, 0, 40)
        sheet.set_column(1, max(len(columns) - 1, 1), 20)

        sheet.write(0, 0, request.env._("%s Report", data['title']), title_format)
        row_index = 1
        for line in data['filter_lines']:
            sheet.write(row_index, 0, line, note_format)
            row_index += 1

        row_index += 1
        for col, column in enumerate(columns):
            sheet.write(row_index, col, column['label'], header_format)
        header_row = row_index
        row_index += 1

        # One indent step per drill level, so the hierarchy survives the
        # export the way it reads on screen and on the printout.
        group_formats = {}
        for row in data['rows']:
            for col, column in enumerate(columns):
                if column['type'] == 'label':
                    key = (row['level'], row['is_group'])
                    if key not in group_formats:
                        group_formats[key] = workbook.add_format({
                            'bold': row['is_group'], 'indent': row['level'],
                        })
                    sheet.write(row_index, col, row['label'] or '', group_formats[key])
                    continue
                value = row['values'].get(column['name'])
                if value is None or value is False or value == '':
                    continue
                if column['type'] == 'date':
                    sheet.write_datetime(row_index, col, value, date_format)
                elif column['type'] == 'monetary':
                    sheet.write_number(row_index, col, value, number_format)
                elif column['type'] == 'integer':
                    sheet.write_number(row_index, col, value)
                else:
                    sheet.write(row_index, col, value)
            row_index += 1

        total_format = workbook.add_format({'bold': True, 'top': 1})
        total_number = workbook.add_format({'bold': True, 'top': 1, 'num_format': '#,##0.00'})
        for col, column in enumerate(columns):
            if column['type'] == 'label':
                sheet.write(row_index, col, request.env._("Total"), total_format)
                continue
            value = data['totals'].get(column['name'])
            if value is None:
                sheet.write_blank(row_index, col, None, total_format)
            elif column['type'] == 'monetary':
                sheet.write_number(row_index, col, value, total_number)
            elif column['type'] == 'integer':
                sheet.write_number(row_index, col, value, total_format)
            else:
                sheet.write_blank(row_index, col, None, total_format)

        if data['truncated']:
            sheet.write(row_index + 2, 0, request.env._(
                "Only the first %s rows are exported. Narrow the filters to see the rest.",
                len(data['rows']),
            ), note_format)

        sheet.autofilter(header_row, 0, row_index - 1, len(columns) - 1)
        sheet.freeze_panes(header_row + 1, 1)
        workbook.close()
        output.seek(0)
        filename = f'hospital_{report_type}_report.xlsx'
        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', content_disposition(filename)),
            ],
        )
