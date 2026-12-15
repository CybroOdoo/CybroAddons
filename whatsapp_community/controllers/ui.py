# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import UserError
from odoo.http import request


class WaCloudUI(http.Controller):
    """JSON endpoints consumed exclusively by the WhatsApp Desktop UI
    OWL client action. All routes require an authenticated Odoo session."""

    @staticmethod
    def _serialize_message(msg):
        return {
            "id": msg.id,
            "direction": msg.direction,
            "body": msg.body or "",
            "message_type": msg.message_type,
            "state": msg.state,
            "timestamp": msg.timestamp.isoformat() if msg.timestamp else False,
            "partner_name": msg.partner_id.name or msg.phone_number or "",
            "failure_reason": msg.failure_reason or "",
            "attachments": msg._format_attachments_for_ui(),
        }

    # ------------------------------------------------------------------
    # Conversations list (sidebar)
    # ------------------------------------------------------------------
    @http.route("/wacloud/ui/conversations", type="jsonrpc", auth="user", methods=["POST"])
    def conversations(self):
        """Return all conversations the current user can access, ordered by
        most-recent inbound message. Includes the last message snippet so the
        sidebar card can show a preview without a second RPC call."""
        env = request.env
        convs = env["wacloud.conversation"].search(
            [], order="last_inbound_at desc nulls last, id desc"
        )
        WaMsg = env["wacloud.message"]
        # one grouped query for every sidebar preview instead of one per
        # conversation (ids grow with time, so max(id) is the latest message)
        last_ids = WaMsg._read_group(
            [("account_id", "in", convs.account_id.ids),
             ("phone_number", "in", convs.mapped("phone_number"))],
            ["account_id", "phone_number"], ["id:max"],
        )
        last_by_key = {
            (account.id, number): msg_id for account, number, msg_id in last_ids
        }
        last_msgs = WaMsg.browse(last_by_key.values())
        last_msgs.fetch(["body", "timestamp", "direction", "state"])
        result = []
        for conv in convs:
            last_msg = WaMsg.browse(last_by_key.get((conv.account_id.id, conv.phone_number)))
            result.append({
                "id": conv.id,
                "phone_number": conv.phone_number,
                "partner_name": conv.partner_id.name or conv.phone_number,
                "partner_id": conv.partner_id.id or False,
                "account_id": conv.account_id.id,
                "account_name": conv.account_id.name or "",
                "display_phone": conv.account_id.display_phone_number or "",
                "is_window_open": conv.is_window_open,
                "message_count": conv.message_count,
                "last_inbound_at": (
                    conv.last_inbound_at.isoformat() if conv.last_inbound_at else False
                ),
                "last_message_body": last_msg.body or "" if last_msg else "",
                "last_message_timestamp": (
                    last_msg.timestamp.isoformat()
                    if last_msg and last_msg.timestamp else False
                ),
                "last_message_direction": last_msg.direction if last_msg else False,
                "last_message_state": last_msg.state if last_msg else False,
            })
        return result

    # ------------------------------------------------------------------
    # Message history for one conversation
    # ------------------------------------------------------------------
    @http.route("/wacloud/ui/messages", type="jsonrpc", auth="user", methods=["POST"])
    def messages(self, conv_id, offset=0, limit=80):
        """Return the latest `limit` messages for `conv_id` in chronological order."""
        conv = request.env["wacloud.conversation"].browse(int(conv_id))
        if not conv.exists():
            return {"error": "conversation_not_found", "messages": []}
        conv.check_access("read")

        # Fetch newest first so `limit` returns the most recent window, then reverse
        # to chronological order (oldest -> newest) for rendering top -> bottom.
        msgs = request.env["wacloud.message"].search(
            [("phone_number", "=", conv.phone_number),
             ("account_id", "=", conv.account_id.id)],
            order="timestamp desc, id desc",
            offset=max(int(offset), 0),
            limit=min(max(int(limit or 80), 1), 200),
        )
        result = [self._serialize_message(m) for m in reversed(msgs)]
        return {
            "messages": result,
            "conv": {
                "id": conv.id,
                "phone_number": conv.phone_number,
                "partner_name": conv.partner_id.name or conv.phone_number,
                "is_window_open": conv.is_window_open,
                "account_name": conv.account_id.name,
            },
        }

    # ------------------------------------------------------------------
    # Incremental message fetch: only messages newer than since_id
    # Used by the 3-second frontend poll for real-time inbound delivery
    # ------------------------------------------------------------------
    @http.route("/wacloud/ui/messages_since", type="jsonrpc", auth="user", methods=["POST"])
    def messages_since(self, conv_id, since_id=0):
        """Return messages newer than `since_id` for the given conversation."""
        conv = request.env["wacloud.conversation"].browse(int(conv_id))
        if not conv.exists():
            return {"messages": []}
        conv.check_access("read")

        domain = [
            ("phone_number", "=", conv.phone_number),
            ("account_id", "=", conv.account_id.id),
        ]
        if since_id:
            domain.append(("id", ">", int(since_id)))

        msgs = request.env["wacloud.message"].search(domain, order="id asc", limit=50)
        return {"messages": [self._serialize_message(m) for m in msgs]}

    # ------------------------------------------------------------------
    # Send a new outbound text/media message
    # ------------------------------------------------------------------
    @http.route("/wacloud/ui/send", type="jsonrpc", auth="user", methods=["POST"])
    def send(self, conv_id, body="", attachment=None):
        """Send an outbound text/media message for the given conversation."""
        body = (body or "").strip()
        conv = request.env["wacloud.conversation"].browse(int(conv_id))
        if not conv.exists():
            return {"error": "conversation_not_found"}
        conv.check_access("read")
        request.env["wacloud.message"].check_access("create")

        attachment_records = request.env["ir.attachment"]
        if attachment and isinstance(attachment, dict) and attachment.get("datas"):
            att_val = {
                "name": attachment.get("name") or "file",
                "datas": attachment.get("datas"),
                "mimetype": attachment.get("mimetype") or "application/octet-stream",
            }
            attachment_records = request.env["ir.attachment"].create(att_val)

        if not body and not attachment_records:
            return {"error": "empty_body"}

        account = conv.account_id
        partner = conv.partner_id
        number = conv.phone_number
        try:
            msg = request.env["wacloud.message"]._send_outbound(
                account, partner, number, body=body, attachments=attachment_records
            )
        except UserError as exc:
            return {"error": str(exc)}

        return self._serialize_message(msg)
