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
import json

from odoo import http
from odoo.http import request

MAX_BODY = 512 * 1024


class AiKitChannelController(http.Controller):

    def _channel(self, channel_id, kind):
        # sudo: deliveries are anonymous; each one is verified against the channel's secret below.
        return request.env["ai.kit.channel"].sudo().search([
            ("id", "=", channel_id), ("kind", "=", kind), ("active", "=", True),
        ])

    def _payload(self):
        raw = request.httprequest.get_data(cache=False)
        if len(raw) > MAX_BODY:
            return raw, None
        try:
            return raw, json.loads(raw)
        except ValueError:
            return raw, None

    @http.route("/ai_kit_community/channel/telegram/<int:channel_id>", type="http", auth="public",
                methods=["POST"], csrf=False, save_session=False)
    def telegram(self, channel_id, **kwargs):
        channel = self._channel(channel_id, "telegram")
        secret = request.httprequest.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if not channel or not channel._check_secret(secret):
            return request.make_response("", status=403)
        _raw, payload = self._payload()
        if payload is not None:
            channel._receive(payload)
        # Always acknowledged: the answer is sent later, and a refusal would make Telegram retry.
        return request.make_response("", status=200)

    @http.route("/ai_kit_community/channel/whatsapp/<int:channel_id>", type="http", auth="public",
                methods=["GET", "POST"], csrf=False, save_session=False)
    def whatsapp(self, channel_id, **kwargs):
        channel = self._channel(channel_id, "whatsapp")
        if not channel:
            return request.make_response("", status=403)
        if request.httprequest.method == "GET":
            # Address verification by Meta: echo the challenge when the verify token matches.
            if kwargs.get("hub.mode") == "subscribe" and channel._check_secret(kwargs.get("hub.verify_token")):
                return request.make_response(
                    str(kwargs.get("hub.challenge") or ""), headers=[("Content-Type", "text/plain")], status=200,
                )
            return request.make_response("", status=403)
        raw, payload = self._payload()
        if not channel._check_whatsapp(raw, request.httprequest.headers.get("X-Hub-Signature-256")):
            return request.make_response("", status=403)
        if payload is not None:
            channel._receive(payload)
        return request.make_response("", status=200)
