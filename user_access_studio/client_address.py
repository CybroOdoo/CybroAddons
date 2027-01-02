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
"""Know the address of the client during XML-RPC and JSON-RPC calls.

Odoo hides the web request while it runs such a call, so the address is kept
aside first. Without it, the allowed addresses of a profile could not be checked.
"""
from contextvars import ContextVar

from odoo.http import request

from odoo.addons.rpc.controllers import jsonrpc, xmlrpc

_address = ContextVar('access_studio_client_address', default=None)


def client_address():
    """Return the address of the client, or None outside of any request."""
    return request.httprequest.remote_addr if request else _address.get()


def _remember_address(dispatch_rpc):
    def dispatch_with_address(*args, **kwargs):
        token = _address.set(client_address())
        try:
            return dispatch_rpc(*args, **kwargs)
        finally:
            _address.reset(token)

    dispatch_with_address.access_studio = True
    return dispatch_with_address


for module in (jsonrpc, xmlrpc):
    if not hasattr(module.dispatch_rpc, 'access_studio'):
        module.dispatch_rpc = _remember_address(module.dispatch_rpc)
