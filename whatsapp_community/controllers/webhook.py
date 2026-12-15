# -*- coding: utf-8 -*-
import hmac
import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WaCloudWebhook(http.Controller):
    """Public endpoints Meta calls directly: GET to verify the callback URL,
    POST to deliver message/status/template events."""

    @http.route("/wacloud/webhook/<int:account_id>", type="http",
                auth="public", csrf=False, methods=["GET"], save_session=False)
    def verify(self, account_id, **params):
        acc = request.env["wacloud.account"].sudo().browse(account_id)
        mode = params.get("hub.mode")
        token = params.get("hub.verify_token") or ""
        challenge = params.get("hub.challenge")
        if (
            acc.exists()
            and mode == "subscribe"
            and acc.webhook_verify_token
            and hmac.compare_digest(token, acc.webhook_verify_token)
        ):
            return request.make_response(
                challenge or "", headers=[("Content-Type", "text/plain")])
        return request.make_response("forbidden", status=403)

    @http.route("/wacloud/webhook/<int:account_id>", type="http",
                auth="public", csrf=False, methods=["POST"], save_session=False)
    def receive(self, account_id, **kw):
        acc = request.env["wacloud.account"].sudo().browse(account_id)
        raw = request.httprequest.get_data()
        signature = request.httprequest.headers.get("X-Hub-Signature-256", "")
        if not acc.exists() or not acc._verify_signature(raw, signature):
            return request.make_response("forbidden", status=403)
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            return request.make_response("bad request", status=400)
        try:
            acc._process_webhook(payload)
        except Exception:
            # Meta retries on non-2xx and on timeout; log and still ACK so a
            # single bad event doesn't cause redelivery storms.
            _logger.exception("wacloud: error processing webhook for account %s", account_id)
        return request.make_response("EVENT_RECEIVED")
