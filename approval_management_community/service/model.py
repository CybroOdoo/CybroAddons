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
"""Approval check for XML-RPC and JSON-RPC.

These two services run without a current request, and on a server with several databases their routes may be
served without this module's controllers. Both look up ``call_kw`` in ``odoo.service.model``, so that is where the
check is added. It does nothing in a database where the module is not installed.
"""
from odoo.service import model as service_model


def patch_call_kw():
    """Wrap the ``call_kw`` used by the object service."""
    original_call_kw = service_model.call_kw

    def call_kw(model, name, args, kwargs):
        Flow = model.env.get('approval.management.flow')
        if Flow is None or not args:
            return original_call_kw(model, name, args, kwargs)

        def call(ids, context):
            return original_call_kw(model, name, [ids, *args[1:]], {**kwargs, 'context': context})

        return Flow._call_or_hold(
            model._name, name, args[0], kwargs.get('context'), call,
            args=args[1:], kwargs={key: value for key, value in kwargs.items() if key != 'context'},
        )

    service_model.call_kw = call_kw
