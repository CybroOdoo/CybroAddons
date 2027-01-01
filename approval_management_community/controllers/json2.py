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
from odoo import http
from odoo.http import request
from odoo.tools import frozendict

from odoo.addons.rpc.controllers.json2 import WebJson2Controller


class ApprovalJson2Controller(WebJson2Controller):
    """Calls through the JSON-2 API."""

    @http.route()
    def web_json_2_rpc(self, __model__, __method__, ids=(), context=frozendict(), **kwargs):
        original = super().web_json_2_rpc

        def call(new_ids, new_context):
            return original(__model__, __method__, ids=new_ids, context=new_context, **kwargs)

        return request.env['approval.management.flow']._call_or_hold(
            __model__, __method__, ids, context, call, kwargs=kwargs)
