# -*- coding: utf-8 -*-
###############################################################################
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
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import json
import traceback
from urllib.parse import quote

from odoo import http
from odoo.http import request
from odoo.tools import html_escape


def content_disposition(filename, disposition_type='attachment'):
    """Build an RFC 6266 compliant Content-Disposition header value."""
    return "{}; filename*=UTF-8''{}".format(
        disposition_type,
        quote(filename, safe='', encoding='utf-8'),
    )


def serialize_exception(exception):
    """Serialize an exception into a JSON-friendly dict."""
    serializer = getattr(http, 'serialize_exception', None)
    if serializer:
        return serializer(exception)
    return {
        'name': type(exception).__qualname__,
        'message': str(exception),
        'arguments': exception.args,
        'context': getattr(exception, 'context', {}),
        'debug': ''.join(traceback.format_exception(exception)),
    }


class TBXLSXReportController(http.Controller):
    @http.route('/pos_dynamic_xlsx_reports', type='http', auth='user',
                methods=['POST'], csrf=False)
    def get_report_xlsx(self, model, options, output_format, report_data,
                        report_name, **kw):
        """
        Generate an XLSX report based on the provided data and return it as a
        response.
        """
        # Only the POS report wizard provides this export; never let the
        # client pick an arbitrary model.
        if model != 'pos.report':
            raise request.not_found()
        uid = request.session.uid
        report_obj = request.env[model].with_user(uid)
        options = options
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
                report_obj.get_pos_xlsx_report(options, response, report_data)
            response.set_cookie('fileToken', token)
            return response
        except Exception as e:
            se = serialize_exception(e)
            error = {
                'code': 200,
                'message': 'Odoo Server Error',
                'data': se
            }
            return request.make_response(html_escape(json.dumps(error)))
