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

from odoo.addons.web.controllers.dataset import DataSet
from odoo.addons.web.controllers.utils import clean_action


class ApprovalDataSet(DataSet):
    """Buttons and method calls of the web client."""

    @http.route()
    def call_kw(self, model, method, args, kwargs, path=None):
        return self._call_or_hold(super().call_kw, model, method, args, kwargs, path)

    @http.route()
    def call_button(self, model, method, args, kwargs, path=None):
        action = self._call_or_hold(super().call_button, model, method, args, kwargs, path)
        return clean_action(action, env=request.env) if isinstance(action, dict) else action

    def _call_or_hold(self, original, model, method, args, kwargs, path):
        """Let ``original`` answer the call, unless documents in it need an approval first."""
        if not args:
            return original(model, method, args, kwargs, path)

        def call(ids, context):
            return original(model, method, [ids, *args[1:]], {**kwargs, 'context': context}, path)

        return request.env['approval.management.flow']._call_or_hold(
            model, method, args[0], kwargs.get('context'), call,
            args=args[1:], kwargs={key: value for key, value in kwargs.items() if key != 'context'},
        )
