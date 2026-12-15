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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
import json
import re
from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import html_escape

ALLOWED_REPORT_MODELS = {
    'sales.report',
    'sale.report.advance',
    'sale.report.analysis',
    'sale.report.category',
    'sale.report.indent',
    'sale.report.invoice',
    'sale.report.weekly',
}


class XLSXReportController(http.Controller):
    """This class is to add sales xlsx reports."""

    @http.route('/xlsx_reports', type='http', auth='user',
                methods=['POST'], csrf=False)
    def get_report_xlsx(self, model, options, output_format,
                        report_name, **kw):
        """This is to pass data required for the xlsx report."""
        token = 'dummy-because-api-expects-one'
        try:
            if not model or model not in ALLOWED_REPORT_MODELS or model not in request.env:
                raise AccessError(request.env._("Access Denied: Invalid report model."))
            if output_format != 'xlsx':
                raise ValueError(request.env._("Unsupported output format."))

            if not request.env.user.has_group('sales_team.group_sale_salesman'):
                raise AccessError(request.env._("Access Denied: Sales permissions required."))

            options_data = json.loads(options) if options else {}
            raw_ids = options_data.get('doc_ids') or options_data.get('ids') or options_data.get('id')
            doc_ids = []
            if isinstance(raw_ids, int):
                doc_ids = [raw_ids]
            elif isinstance(raw_ids, (list, tuple, set)):
                for item in raw_ids:
                    if isinstance(item, int):
                        doc_ids.append(item)
                    elif isinstance(item, str):
                        for match in re.findall(r'\d+', item):
                            doc_ids.append(int(match))
            elif isinstance(raw_ids, str):
                for match in re.findall(r'\d+', raw_ids):
                    doc_ids.append(int(match))

            records = request.env[model].browse(doc_ids).exists() if doc_ids else request.env[model]
            if not records:
                raise AccessError(request.env._("Access Denied: Specified records do not exist."))
            records.check_access('read')

            response = request.make_response(
                None,
                headers=[('Content-Type', 'application/vnd.ms-excel'),
                         ('Content-Disposition',
                          content_disposition(report_name + '.xlsx'))
                          ]
            )
            records.get_xlsx_report(options_data, response)
            response.set_cookie('fileToken', token)
            return response
        except Exception:
            error = {
                'code': 200,
                'message': 'Odoo Server Error',
            }
            return request.make_response(html_escape(json.dumps(error)))
