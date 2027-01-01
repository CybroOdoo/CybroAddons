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

from odoo.addons.web.controllers.action import Action
from odoo.addons.web.controllers.utils import clean_action


class ApprovalAction(Action):
    """Server actions started from the Action menu or from a button.

    ``load_breadcrumbs`` can run a server action too, but without any selected record, so there is no document to
    hold there.
    """

    @http.route()
    def run(self, action_id, context=None):
        original = super().run

        def call(ids, new_context):
            return original(ids[0], context=new_context)

        result = request.env['approval.management.flow']._call_or_hold(
            'ir.actions.server', 'run', [action_id], {**request.env.context, **(context or {})}, call)
        return clean_action(result, env=request.env) if isinstance(result, dict) and result else result
