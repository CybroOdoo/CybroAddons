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
from odoo import models
from odoo.addons.bus.websocket import wsrequest
from odoo.http.session import SessionExpiredException, logout, session_store


class IrWebsocket(models.AbstractModel):
    """Apply the IP restriction to the live (websocket) connection."""
    _inherit = 'ir.websocket'

    @classmethod
    def _authenticate(cls):
        """Checked on every message received from the client."""
        uid = wsrequest.session.uid
        if uid is not None and not wsrequest.env['res.users']._is_ip_allowed(
                uid, wsrequest.httprequest.remote_addr):
            logout(wsrequest.session, keep_db=True)
            session_store().save(wsrequest.session)
            raise SessionExpiredException()
        super()._authenticate()
