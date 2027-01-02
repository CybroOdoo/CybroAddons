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
from odoo.http import request
from odoo.http.stream import content_disposition


class AccessStudioController(http.Controller):

    @http.route('/user_access_studio/export', type='http', auth='user', readonly=True)
    def export_profiles(self, ids):
        """Download profiles as a file; the access rights of the user apply."""
        profiles = request.env['access.studio.profile'].browse(
            int(id_) for id_ in ids.split(',') if id_.isdecimal()).exists()
        profiles.check_access('read')
        content = json.dumps(profiles._export_profiles(), indent=2, ensure_ascii=False)
        return request.make_response(content, headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Disposition', content_disposition('access_profiles.json')),
        ])
