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
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace

from werkzeug.local import LocalStack

import odoo.http as http


ATTACH_IN_CHATTER_PARAM = "custom_report.is_attach_pdf_in_chatter"


def is_attach_pdf_in_chatter(env):
    """Return True when the 'Attach Background PDF in Chatter' setting is on."""
    param = env["ir.config_parameter"].sudo().search(
        [("key", "=", ATTACH_IN_CHATTER_PARAM)], limit=1)
    return (param.value or "").strip().lower() in ("true", "1")


@contextmanager
def wkhtmltopdf_request(env):
    """
    Provide a minimal `odoo.http.request` for PDF generation executed outside a
    real HTTP request (e.g. background threads).

    Odoo only passes a cookie jar to wkhtmltopdf when `odoo.http.request` exists.
    Without that cookie jar, wkhtmltopdf can't load `/web/assets` in multi-db
    mode unless `dbfilter` forces a single database, resulting in missing CSS.
    """
    allowed_company_ids = env.context.get("allowed_company_ids")
    if isinstance(allowed_company_ids, (list, tuple)):
        allowed_company_ids = list(allowed_company_ids)
    else:
        allowed_company_ids = env.user.company_ids.ids

    session_context = {}
    lang = env.context.get("lang") or env.user.lang
    tz = env.context.get("tz") or env.user.tz
    if lang:
        session_context["lang"] = lang
    if tz:
        session_context["tz"] = tz
    if allowed_company_ids:
        session_context["allowed_company_ids"] = allowed_company_ids

    session_dict = {
        "db": env.cr.dbname,
        "uid": env.uid,
        "login": env.user.login if env.uid else None,
        # This must be JSON-serializable: Odoo sessions are persisted as JSON.
        "context": session_context,
    }
    
    class MockSession(dict):
        def __getattr__(self, item):
            return self.get(item)
            
    session = MockSession(session_dict)
            
    fake_request = SimpleNamespace(session=session, db=session["db"])
    pop = _push_request(fake_request)
    try:
        yield
    finally:
        if pop:
            pop()


def _push_request(fake_request):
    """Make `fake_request` the current `odoo.http.request`.

    Odoo 20.0 no longer exposes `odoo.http._request_stack`; the current
    request is resolved through the storage wrapped by the `odoo.http.request`
    proxy (a werkzeug LocalStack or a ContextVar). Returns a callable that
    restores the previous state, or None if no storage could be found.
    """
    stack = getattr(http, "_request_stack", None)
    if stack is not None and hasattr(stack, "push"):
        stack.push(fake_request)
        return stack.pop

    proxy = http.request
    candidates = []
    try:
        candidates.append(object.__getattribute__(proxy, "_LocalProxy__wrapped"))
    except AttributeError:
        pass
    try:
        getter = object.__getattribute__(proxy, "_get_current_object")
        for cell in getattr(getter, "__closure__", None) or ():
            try:
                candidates.append(cell.cell_contents)
            except ValueError:
                pass
    except AttributeError:
        pass
    for name in dir(http):
        if "request" in name.lower():
            candidates.append(getattr(http, name, None))

    for target in candidates:
        if isinstance(target, ContextVar):
            token = target.set(fake_request)
            return lambda: target.reset(token)
        if isinstance(target, LocalStack):
            target.push(fake_request)
            return target.pop
    return None
