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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
from odoo import http
from werkzeug.exceptions import Forbidden
from odoo.http.stream import content_disposition
from odoo.http import request
from odoo.tools import html_escape


class XLSXReportController(http.Controller):
    """This is used to call the xlsx report function"""

    @http.route(['/excel_report_designer/xlsx_reports', '/xlsx_reports'], type='http', auth='user',
                methods=['POST'])
    def get_report_xlsx(self, model, options, output_format, report_name, **kw):
        """this is used to call the function"""
        if model not in ('report.excel', 'excel.report.wizards'):
            # Cooperative fallback if model has get_xlsx_report and user has read access
            if model in request.env and hasattr(request.env[model], 'get_xlsx_report'):
                try:
                    request.env[model].check_access('read')
                except Exception:
                    raise Forbidden()
            else:
                raise Forbidden()
        uid = request.session.uid
        report_obj = request.env[model].with_user(uid)
        options = json.loads(options)
        token = 'dummy-because-api-expects-one'
        try:
            if output_format == 'xlsx':
                response = request.make_response(
                    None,
                    headers=[
                        ('Content-Type', 'application/vnd.ms-excel'),
                        ('Content-Disposition',
                         content_disposition(report_name + '.xlsx'))
                    ]
                )
                report_obj.get_xlsx_report(options, response)
            response.set_cookie('fileToken', token)
            return response
        except Exception as e:
            se = http.serialize_exception(e)
            error = {
                'code': 200,
                'message': 'Odoo Server Error',
                'data': se
            }
            return request.make_response(html_escape(json.dumps(error)))
