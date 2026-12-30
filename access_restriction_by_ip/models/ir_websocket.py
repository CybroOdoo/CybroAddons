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
from odoo import http, models
from odoo.addons.bus.websocket import wsrequest
from odoo.http import SessionExpiredException


class IrWebsocket(models.AbstractModel):
    """Apply the IP restriction to the live (websocket) connection."""
    _inherit = 'ir.websocket'

    @classmethod
    def _authenticate(cls):
        """Checked on every message received from the client."""
        uid = wsrequest.session.uid
        if uid is not None and not wsrequest.env['res.users']._is_ip_allowed(
                uid, wsrequest.httprequest.remote_addr):
            wsrequest.session.logout(keep_db=True)
            http.root.session_store.save(wsrequest.session)
            raise SessionExpiredException()
        super()._authenticate()
