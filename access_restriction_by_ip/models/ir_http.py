# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Swaraj R (odoo@cybrosys.com)
#
#    This program is free software: you can modify
#    it under the terms of the GNU Affero General Public License (AGPL) as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
################################################################################
from odoo import api, http, models
from odoo.http import request


class IrHttp(models.AbstractModel):
    """Apply the IP restriction to every request, not only at login."""
    _inherit = 'ir.http'

    @classmethod
    def _authenticate_explicit(cls, auth):
        """Covers every routed request (web client, mobile app, ...)."""
        cls._logout_if_ip_not_allowed()
        super()._authenticate_explicit(auth)

    @classmethod
    def _serve_fallback(cls):
        """Covers URLs without a route (website pages, redirects, 404), which
        are served without going through _authenticate_explicit."""
        if cls._logout_if_ip_not_allowed():
            cls._auth_method_public()
        return super()._serve_fallback()

    @classmethod
    def _logout_if_ip_not_allowed(cls):
        """Log the session out as soon as it is used from a disallowed IP."""
        uid = request.session.uid
        if uid is not None and not request.env['res.users']._is_ip_allowed(uid):
            request.session.logout(keep_db=True)
            # persist now: the session is not saved if the request then fails
            http.root.session_store.save(request.session)
            request.env = api.Environment(
                request.env.cr, None, request.session.context)
            return True
        return False

    @classmethod
    def _auth_method_bearer(cls):
        """Covers requests authenticated with an API key bearer token."""
        super()._auth_method_bearer()
        request.env['res.users']._check_allowed_ip(request.env.uid)
