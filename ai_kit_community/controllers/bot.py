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
from odoo.exceptions import UserError
from odoo.http import request


class AiKitBotController(http.Controller):
    """Public chat. Visitors are anonymous: a chat is reached only through its random token."""

    def _session(self, token):
        if not isinstance(token, str) or len(token) < 20:
            return request.env["ai.kit.bot.session"]
        # sudo: the token is the visitor's only credential.
        return request.env["ai.kit.bot.session"].sudo().search([
            ("token", "=", token), ("state", "!=", "closed"), ("bot_id.state", "=", "published"),
        ], limit=1)

    @http.route("/ai_kit_community/bot/start", type="jsonrpc", auth="public")
    def start(self, bot_id=None):
        # sudo: the public description of a published bot.
        bot = request.env["ai.kit.bot"].sudo().search([
            ("id", "=", bot_id if isinstance(bot_id, int) and not isinstance(bot_id, bool) else 0),
            ("state", "=", "published"), ("website_enabled", "=", True),
        ])
        if not bot:
            return {"error": request.env._("This chat is not available.")}
        try:
            session = bot._start_session(address=request.httprequest.remote_addr or "")
        except UserError as error:
            return {"error": str(error)}
        return {"token": session.token, "bot": bot._public_info()}

    @http.route("/ai_kit_community/bot/message", type="jsonrpc", auth="public")
    def message(self, token=None, text=None, after=0):
        session = self._session(token)
        if not session:
            return {"error": request.env._("This chat has ended. Start a new one.")}
        try:
            if session.state == "human":
                session.bot_id._relay_visitor(session, text if isinstance(text, str) else "")
            else:
                session.bot_id._answer(session, text if isinstance(text, str) else "")
        except UserError as error:
            return {"error": str(error)}
        return session._to_client(after if isinstance(after, int) else 0)

    @http.route("/ai_kit_community/bot/handoff", type="jsonrpc", auth="public")
    def handoff(self, token=None, name=None, email=None, after=0):
        session = self._session(token)
        if not session:
            return {"error": request.env._("This chat has ended. Start a new one.")}
        try:
            session.bot_id._hand_off(
                session, name if isinstance(name, str) else "", email if isinstance(email, str) else "",
            )
        except UserError as error:
            return {"error": str(error)}
        return session._to_client(after if isinstance(after, int) else 0)

    @http.route("/ai_kit_community/bot/poll", type="jsonrpc", auth="public")
    def poll(self, token=None, after=0):
        session = self._session(token)
        if not session:
            return {"error": request.env._("This chat has ended. Start a new one.")}
        return session._to_client(after if isinstance(after, int) else 0)
