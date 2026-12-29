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
from odoo import api, models
from odoo.http import request
from odoo.http.session import logout, session_store


class IrHttp(models.AbstractModel):
    """Apply the IP restriction to every request, not only at login."""
    _inherit = 'ir.http'

    @classmethod
    def _authenticate_explicit(cls, routing):
        """Covers every routed request (web client, mobile app, ...)."""
        cls._logout_if_ip_not_allowed()
        super()._authenticate_explicit(routing)
        # users identified by something else than the session: API key
        # bearer tokens, the Outlook plugin, ...
        uid = request.env.uid
        if uid and uid != request.session.uid:
            request.env['res.users']._check_allowed_ip(uid)

    @classmethod
    def _serve_fallback(cls):
        """Covers URLs without a route (website pages, redirects, 404)."""
        if cls._logout_if_ip_not_allowed():
            cls._auth_method_public({})
        return super()._serve_fallback()

    @classmethod
    def _logout_if_ip_not_allowed(cls):
        """Log the session out as soon as it is used from a disallowed IP."""
        uid = request.session.uid
        if uid is not None and not request.env['res.users']._is_ip_allowed(uid):
            logout(request.session, keep_db=True)
            # persist now: the session is not saved if the request then fails
            session_store().save(request.session)
            # keep what is already known about the request (host_id, ...)
            request.env = api.Environment(request.env.cr, None, dict(
                request.env.context, **request.session.context))
            return True
        return False
