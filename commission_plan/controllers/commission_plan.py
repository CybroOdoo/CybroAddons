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
from urllib.parse import quote

from odoo import http
from odoo.http import request
from odoo.tools import html_escape


def content_disposition(filename, disposition_type='attachment'):
    """Build an RFC 6266 Content-Disposition header value (UTF-8 filename)."""
    return "{}; filename*=UTF-8''{}".format(
        disposition_type,
        quote(filename, safe=''),
    )


def _serialize_exception(error):
    """Serialize an exception, using Odoo's helper when available."""
    serializer = getattr(http, 'serialize_exception', None)
    if serializer:
        return serializer(error)
    return {
        'name': type(error).__module__ + '.' + type(error).__name__,
        'message': str(error),
        'arguments': error.args,
    }


class XLSXReportController(http.Controller):
    """Xlsx report function is defined here"""

    @http.route('/xlsx_reports', type='http', auth='user', methods=['POST'], csrf=False)
    def get_report_xlsx(self, model, options, output_format, report_name, **kw):
        """Function is called to print xlsx report"""
        if model != 'commission.report':
            raise request.not_found()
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
                        ('Content-Disposition', content_disposition(report_name + '.xlsx'))
                    ]
                )
                report_obj.get_xlsx_report(options, response)
                response.set_cookie('fileToken', token)
                return response
        except Exception as error:
            serialize_exception = _serialize_exception(error)
            error = {
                'code': 200,
                'message': 'Odoo Server Error',
                'data': serialize_exception
            }
            return request.make_response(html_escape(json.dumps(error)))
