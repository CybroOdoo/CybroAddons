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
import hashlib
import hmac
import logging
import secrets
import time

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools import http_client
from ..tools.provider_errors import ProviderError
from .ai_kit_engine import BlockedError

_logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
WHATSAPP_API = "https://graph.facebook.com"
MAX_OUTGOING = 3500
MAX_INCOMING = 4000
# A delivery older than this is refused: it is either a replay or too late to answer.
MAX_AGE_SECONDS = 24 * 3600


class AiKitChannel(models.Model):
    _name = "ai.kit.channel"
    _description = "AI Kit Messaging Channel"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, ondelete="cascade", default=lambda self: self.env.company,
    )
    kind = fields.Selection(
        selection=[("telegram", "Telegram"), ("whatsapp", "WhatsApp")], required=True, default="telegram",
    )
    token = fields.Char(
        string="Access Token", groups="ai_kit_community.ai_kit_community_group_admin", copy=False,
        help="Telegram: the bot token from BotFather. WhatsApp: the access token of the business app.",
    )
    webhook_secret = fields.Char(
        readonly=True, copy=False, groups="ai_kit_community.ai_kit_community_group_admin",
        default=lambda self: secrets.token_urlsafe(32),
        help="Telegram sends it back with every delivery. For WhatsApp it is the verify token.",
    )
    app_secret = fields.Char(
        string="App Secret", groups="ai_kit_community.ai_kit_community_group_admin", copy=False,
        help="WhatsApp only: used to check the signature of every delivery.",
    )
    phone_number_ref = fields.Char(string="Phone Number ID", help="WhatsApp only.")
    api_version = fields.Char(string="Graph API Version", default="v23.0", help="WhatsApp only.")
    assistant_id = fields.Many2one(
        "ai.kit.assistant", string="Assistant For Linked Users", ondelete="set null",
        help="Answers people who linked their Odoo account. Leave empty for the general assistant.",
    )
    bot_id = fields.Many2one(
        "ai.kit.bot", string="Public Bot For Everyone Else", ondelete="set null",
        help="Answers people without a linked account, from its knowledge only. "
             "Leave empty to answer linked users only.",
    )
    webhook_url = fields.Char(compute="_compute_webhook_url")
    contact_ids = fields.One2many("ai.kit.channel.contact", "channel_id", string="Contacts")
    state = fields.Selection(
        selection=[("untested", "Not Connected"), ("ok", "Connected"), ("error", "Failed")],
        default="untested", readonly=True, copy=False,
    )
    last_error = fields.Text(
        readonly=True, copy=False, groups="ai_kit_community.ai_kit_community_group_admin",
    )

    @api.depends("kind")
    def _compute_webhook_url(self):
        base = self.get_base_url() if self else ""
        for channel in self:
            channel.webhook_url = (
                f"{channel.get_base_url() or base}/ai_kit_community/channel/{channel.kind}/{channel.id}"
                if channel.id else False
            )

    # ------------------------------------------------------------------
    # Outgoing
    # ------------------------------------------------------------------

    def _post(self, url, payload, headers=None):
        self.ensure_one()
        return http_client.request_json("POST", url, {"Content-Type": "application/json", **(headers or {})}, payload, 30)

    def _safe_error(self, error):
        """Text of a failure without the access token, which Telegram carries in the address."""
        self.ensure_one()
        detail = (error.detail or error.kind)[:500]
        token = self.sudo().token  # sudo: read only to strip it from the text
        return detail.replace(token, "***") if token else detail

    def _send(self, external_ref, text):
        """Send ``text`` to a contact, in several messages when it is long. Returns whether it went out."""
        self.ensure_one()
        # sudo: the token authenticates the call for users who may not read it.
        channel = self.sudo()
        text = (text or "").strip()
        if not text or not channel.token:
            return False
        try:
            for start in range(0, len(text), MAX_OUTGOING):
                part = text[start:start + MAX_OUTGOING]
                if channel.kind == "telegram":
                    channel._post(
                        f"{TELEGRAM_API}/bot{channel.token}/sendMessage", {"chat_id": external_ref, "text": part},
                    )
                else:
                    channel._post(
                        f"{WHATSAPP_API}/{channel.api_version}/{channel.phone_number_ref}/messages",
                        {"messaging_product": "whatsapp", "to": external_ref, "type": "text", "text": {"body": part}},
                        {"Authorization": f"Bearer {channel.token}"},
                    )
        except ProviderError as error:
            _logger.warning("AI Kit could not send on channel %s: %s", channel.id, error.kind)
            channel.write({"state": "error", "last_error": channel._safe_error(error)})
            return False
        return True

    @api.model
    def _push_to_session(self, session, text):
        """Deliver an operator's answer to a public chat that lives on a messaging channel."""
        if session.source == "website" or not session.external_ref:
            return
        contact = self.env["ai.kit.channel.contact"].sudo().search([  # sudo: bookkeeping lookup
            ("session_id", "=", session.id),
        ], limit=1)
        if contact:
            contact.channel_id._send(contact.external_ref, text)

    def action_register_webhook(self):
        """Telegram: tell the service where to deliver messages. WhatsApp is set up in the Meta dashboard."""
        self.ensure_one()
        self.check_access("write")
        if self.kind != "telegram":
            raise UserError(self.env._(
                "For WhatsApp, enter the delivery address and the verify token shown here in the Meta app dashboard.",
            ))
        if not self.token:
            raise UserError(self.env._("Enter the bot token first."))
        try:
            self._post(f"{TELEGRAM_API}/bot{self.token}/setWebhook", {
                "url": self.webhook_url, "secret_token": self.webhook_secret, "allowed_updates": ["message"],
            })
        except ProviderError as error:
            self.write({"state": "error", "last_error": self._safe_error(error)})
            raise UserError(self.env._("Telegram refused the registration: %s", self._safe_error(error))) from error
        self.write({"state": "ok", "last_error": False})
        return True

    # ------------------------------------------------------------------
    # Incoming
    # ------------------------------------------------------------------

    def _check_secret(self, header_secret):
        self.ensure_one()
        secret = self.sudo().webhook_secret or ""  # sudo: verifying an anonymous delivery
        return bool(secret) and hmac.compare_digest(secret, header_secret or "")

    def _check_whatsapp(self, body, signature):
        self.ensure_one()
        app_secret = self.sudo().app_secret or ""  # sudo: verifying an anonymous delivery
        if not app_secret or not (signature or "").startswith("sha256="):
            return False
        expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature[7:])

    def _parse(self, payload):
        """Return the text messages of a delivery as ``(delivery id, sender id, sender name, text, timestamp)``."""
        self.ensure_one()
        rows = []
        if self.kind == "telegram":
            message = payload.get("message") if isinstance(payload.get("message"), dict) else {}
            chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
            if message.get("text") and chat.get("type") == "private" and payload.get("update_id") is not None:
                sender = message.get("from") if isinstance(message.get("from"), dict) else {}
                rows.append((
                    str(payload["update_id"]), str(chat.get("id")), str(sender.get("first_name") or ""),
                    str(message["text"]), message.get("date"),
                ))
            return rows
        for entry in payload.get("entry") or []:
            for change in (entry.get("changes") or []) if isinstance(entry, dict) else []:
                value = change.get("value") if isinstance(change, dict) and isinstance(change.get("value"), dict) else {}
                names = {
                    str(contact.get("wa_id")): str((contact.get("profile") or {}).get("name") or "")
                    for contact in value.get("contacts") or [] if isinstance(contact, dict)
                }
                for message in value.get("messages") or []:
                    if not isinstance(message, dict) or message.get("type") != "text" or not message.get("id"):
                        continue
                    sender = str(message.get("from") or "")
                    rows.append((
                        str(message["id"]), sender, names.get(sender, ""),
                        str((message.get("text") or {}).get("body") or ""), message.get("timestamp"),
                    ))
        return rows

    def _receive(self, payload):
        """Queue the messages of a verified delivery; replays and stale deliveries are dropped.

        :returns: the number of messages queued
        """
        self.ensure_one()
        Inbound = self.env["ai.kit.channel.message"].sudo()  # sudo: anonymous delivery, already verified
        now = time.time()
        fresh = {}
        for delivery_id, sender, sender_name, text, timestamp in self._parse(payload if isinstance(payload, dict) else {}):
            try:
                age = now - float(timestamp)
            except (TypeError, ValueError):
                continue
            if sender and text.strip() and age <= MAX_AGE_SECONDS:
                fresh.setdefault(delivery_id, {
                    "channel_id": self.id,
                    "external_ref": delivery_id,
                    "sender": sender,
                    "sender_name": sender_name[:80],
                    "text": text.strip()[:MAX_INCOMING],
                })
        known = set(Inbound.search([
            ("channel_id", "=", self.id), ("external_ref", "in", list(fresh)),
        ]).mapped("external_ref"))
        queued = Inbound.create([vals for delivery_id, vals in fresh.items() if delivery_id not in known])
        if queued:
            self.env.ref("ai_kit_community.ai_kit_channel_cron")._trigger()
        return len(queued)

    def _reply_to(self, contact, text):
        """Work out the answer to one incoming message. ``self`` and ``contact`` are superuser records."""
        self.ensure_one()
        command, _separator, argument = text.partition(" ")
        command = command.lower()
        if command in ("/start", "/help"):
            return self.env._(
                "Hello! Send me a question. Commands: /link CODE to link your Odoo account, "
                "/unlink to remove the link, /new to start a new conversation.",
            )
        if command == "/link":
            user = self.env["ai.kit.user.setting"]._redeem_link_code(argument.strip())
            if not user:
                return self.env._("This link code is not valid or has expired.")
            contact.write({"user_id": user.id, "conversation_id": False, "session_id": False})
            # The account owner hears about every new link, in case it was not them.
            # sudo: a notice from AI Kit to the user about their own account.
            user.partner_id.sudo().message_notify(
                partner_ids=user.partner_id.ids,
                subject=self.env._("A messaging account was linked to your Odoo account"),
                body=self.env._(
                    "%(contact)s on %(channel)s can now use the assistant with your access rights. "
                    "If this was not you, ask an administrator to remove the link.",
                    contact=contact.name or contact.external_ref, channel=self.name,
                ),
                author_id=self.env.ref("base.partner_root").id,
            )
            return self.env._("Linked to %s. You can now ask about your Odoo data.", user.name)
        if command == "/unlink":
            contact.write({"user_id": False, "conversation_id": False})
            return self.env._("The link to your Odoo account was removed.")
        if command == "/new":
            contact.write({"conversation_id": False, "session_id": False})
            return self.env._("Starting a new conversation.")
        if contact.user_id:
            return self._reply_as_user(contact, text)
        if not self.bot_id or self.bot_id.state != "published":
            return self.env._(
                "This assistant works with a linked Odoo account. In Odoo, open your AI preferences, "
                "create a link code and send it here as: /link CODE",
            )
        bot = self.bot_id
        session = contact.session_id
        if not session or session.state == "closed":
            session = bot._start_session(source=self.kind, external_ref=contact.external_ref)
            contact.session_id = session
        if session.state == "human":
            bot._relay_visitor(session, text)
            return ""
        if bot.handoff_enabled and command == "/human":
            bot._hand_off(session, name=contact.name)
            return self.env._("A person of the team has been asked to join.")
        reply = bot._answer(session, text).content
        return f"{reply}\n\n— {bot.disclosure}" if len(session.message_ids) <= 2 else reply

    def _reply_as_user(self, contact, text):
        """Answer a linked user with their own rights; changes wait for their approval in Odoo."""
        self.ensure_one()
        user = contact.user_id
        if not self.env["ai.kit.engine"]._usable_run_as(user):
            # The account was archived: the link dies with it.
            contact.write({"user_id": False, "conversation_id": False})
            return self.env._("Your Odoo account is no longer active, so the link was removed.")
        env = self.env(user=user.id, su=False, context={"allowed_company_ids": self.company_id.ids, "lang": user.lang})
        conversation = contact.conversation_id.with_env(env)
        try:
            with env.cr.savepoint():
                if not conversation:
                    # sudo: only AI Kit sets where a conversation comes from; it is then used as the user.
                    conversation = env["ai.kit.conversation"].sudo().create({
                        "origin": "channel", "assistant_id": self.assistant_id.id,
                        "user_id": user.id, "company_id": self.company_id.id,
                    }).with_env(env)
                payload = conversation.send_message(text)
        except BlockedError as error:
            return str(error)
        except (UserError, AccessError) as error:
            return self.env._("I could not answer: %s", error)
        contact.conversation_id = conversation.id
        answer = payload["messages"][-1]
        reply = answer["content"] or answer["error"] or ""
        if answer["state"] == "waiting":
            reply += "\n\n" + self.env._("I proposed changes. Approve or reject them in Odoo, in the AI Kit panel.")
        return reply

    @api.model
    def _cron_process(self, batch_limit=50):
        """Answer queued messages, one transaction each."""
        Inbound = self.env["ai.kit.channel.message"]
        pending = Inbound.search([("state", "=", "new")], order="id", limit=batch_limit)
        for index, inbound in enumerate(pending):
            inbound._process()
            if not self.env["ir.cron"]._commit_progress(1, remaining=len(pending) - index - 1):
                break
        if Inbound.search_count([("state", "=", "new")], limit=1):
            self.env.ref("ai_kit_community.ai_kit_channel_cron")._trigger()
