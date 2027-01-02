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
from odoo import models
from odoo.exceptions import AccessDenied
from odoo.http import request
from odoo.http.session import SessionExpiredException


class IrHttp(models.AbstractModel):
    """Close the sessions an access profile no longer accepts."""
    _inherit = 'ir.http'

    @classmethod
    def _authenticate_explicit(cls, routing):
        super()._authenticate_explicit(routing)
        if request.session.uid:
            # pages without authentication, such as the web client itself, have no user
            # in their environment; only reading them is checked, to keep the login form open
            if routing['auth'] == 'none' and request.httprequest.method != 'GET':
                return
            user = request.env['res.users'].sudo().browse(request.session.uid)
            if refusal := user._access_studio_session_refusal(request.session):
                # the error handler logs the session out and saves it: doing it here
                # would make it believe that nobody was connected
                raise SessionExpiredException(refusal)
        elif routing['auth'] != 'none' and request.env.uid and not request.env.user._is_public():
            if refusal := request.env.user._access_studio_refusal():
                # a request authenticated by an API key
                raise AccessDenied(refusal)

    @classmethod
    def _handle_debug(cls):
        super()._handle_debug()
        if request.session.debug and request.session.uid:
            # the page of the web client has no user in its environment yet
            user = request.env['res.users'].sudo().browse(request.session.uid)
            if user._access_studio_login_rules().get('disable_debug'):
                request.session.debug = ''
