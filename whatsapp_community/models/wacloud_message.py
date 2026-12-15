# -*- coding: utf-8 -*-
import logging
from datetime import UTC, datetime

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..tools.cloud_api import WaCloudError

_logger = logging.getLogger(__name__)

MEDIA_TYPES = ("image", "document", "video", "audio", "voice", "sticker")
MEDIA_HEADERS = ("image", "document", "video")

# Meta error codes for which a later retry can succeed (rate limits,
# temporary outages). Everything else — closed 24h window, invalid number,
# paused template... — fails again identically, so it is never auto-retried.
RETRYABLE_CODES = {"1", "2", "4", "80007", "130429", "131000", "131016", "131056", "133004"}


def _is_retryable(exc):
    return bool(exc.retryable or str(exc.code or "") in RETRYABLE_CODES)


class WaCloudMessage(models.Model):
    _name = "wacloud.message"
    _description = "WhatsApp Message"
    _rec_name = "wa_message_id"
    _order = "timestamp desc, id desc"

    account_id = fields.Many2one("wacloud.account", required=True, index=True)
    company_id = fields.Many2one(related="account_id.company_id", store=True, index=True)
    direction = fields.Selection([("inbound", "Inbound"), ("outbound", "Outbound")],
                                  required=True)
    wa_message_id = fields.Char("Meta Message ID", index=True, copy=False)
    partner_id = fields.Many2one("res.partner", index=True)
    phone_number = fields.Char()
    message_type = fields.Selection([
        ("text", "Text"), ("image", "Image"), ("document", "Document"),
        ("video", "Video"), ("audio", "Audio"), ("voice", "Voice"),
        ("template", "Template"), ("interactive", "Interactive"),
        ("location", "Location"), ("contacts", "Contacts"),
        ("button", "Button"), ("reaction", "Reaction"), ("sticker", "Sticker"),
    ], default="text")
    body = fields.Text()
    attachment_ids = fields.Many2many("ir.attachment")
    template_id = fields.Many2one("wacloud.template")
    mail_message_id = fields.Many2one("mail.message")
    channel_id = fields.Many2one("discuss.channel")
    res_model = fields.Char()
    res_id = fields.Integer(index=True)
    state = fields.Selection([
        ("queued", "Queued"), ("sent", "Sent"), ("delivered", "Delivered"),
        ("read", "Read"), ("failed", "Failed"), ("received", "Received"),
    ], default="queued")
    failure_type = fields.Char()
    failure_reason = fields.Char()
    retry_count = fields.Integer(default=0)
    is_retryable = fields.Boolean(
        help="Failure is transient (rate limit / Meta outage): the retry cron "
             "may resend it. Network timeouts are not retryable because the "
             "message may already have been delivered.")
    timestamp = fields.Datetime(default=fields.Datetime.now)
    interactive_payload = fields.Json(
        help="Interactive (buttons/list) payload of a bot menu, kept for resending.")
    automation_rule_id = fields.Many2one(
        "wacloud.automation.rule", ondelete="set null",
        help="Automated trigger that queued this message.")

    # chat history and sidebar queries filter on (account, number)
    _account_phone_idx = models.Index("(account_id, phone_number, id)")

    @api.model
    def _get_whatsapp_media_type(self, mimetype):
        if not mimetype:
            return "document"
        mimetype = mimetype.lower()
        if mimetype.startswith("image/"):
            return "image"
        elif mimetype.startswith("video/"):
            return "video"
        elif mimetype.startswith("audio/"):
            return "audio"
        return "document"

    @api.model
    def _upload_attachment(self, client, att):
        # Odoo 20: binary fields read as BinaryValue (raw bytes), not base64
        file_bytes = bytes(att.raw) if att.raw else b""
        mtype = self._get_whatsapp_media_type(att.mimetype)
        media = client.upload_media(
            file_bytes, att.mimetype or "application/octet-stream", att.name or "file"
        )
        return mtype, media.get("id")

    @api.model
    def _send_media_attachment(self, client, number, att, caption=None):
        mtype, media_id = self._upload_attachment(client, att)
        filename_param = att.name if mtype == "document" else None
        res = client.send_media(
            number, mtype, media_id=media_id,
            filename=filename_param, caption=caption,
        )
        return mtype, res

    def _format_attachments_for_ui(self):
        self.ensure_one()
        attachments = []
        for att in self.sudo().attachment_ids:
            mtype = att.mimetype or ""
            fname = (att.name or "").lower()
            if not mtype or mtype == "application/octet-stream":
                if fname.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                    mtype = "image/" + fname.split(".")[-1].replace("jpg", "jpeg")
                elif fname.endswith((".mp4", ".webm", ".3gp", ".mov")):
                    mtype = "video/" + fname.split(".")[-1]
                elif fname.endswith((".mp3", ".ogg", ".wav", ".aac", ".m4a")):
                    mtype = "audio/" + fname.split(".")[-1]
            attachments.append({
                "id": att.id,
                "name": att.name,
                "mimetype": mtype,
                "url": f"/web/content/{att.id}?download=true",
                "raw_url": f"/web/content/{att.id}",
                "is_image": mtype.startswith("image/"),
                "is_video": mtype.startswith("video/"),
                "is_audio": mtype.startswith("audio/"),
            })
        return attachments

    # -- outbound ----------------------------------------------------------
    # Every outbound message goes through the same three steps:
    #   _prepare_outbound()  create the record in state "queued"
    #   _deliver()           call the Cloud API, store the result
    #   _after_delivery()    mirror into the Discuss channel + notify the UI
    # _send_outbound() runs them back to back; automated triggers only
    # prepare and leave delivery to the queue cron (after their commit).
    @api.model
    def _send_outbound(self, account, partner, number, *, body=None, template=None,
                        record=None, attachments=None, interactive=None,
                        post_to_channel=True):
        msg = self._prepare_outbound(
            account, partner, number, body=body, template=template, record=record,
            attachments=attachments, interactive=interactive)
        msg._deliver()
        msg._after_delivery(post_to_channel=post_to_channel)
        return msg

    @api.model
    def _prepare_outbound(self, account, partner, number, *, body=None, template=None,
                           record=None, attachments=None, interactive=None,
                           automation_rule=None):
        conv = self.env["wacloud.conversation"].sudo()._get_or_create(account, partner, number)
        if interactive:
            mtype = "interactive"
        elif template:
            mtype = "template"
        elif attachments:
            mtype = self._get_whatsapp_media_type(attachments[0].mimetype)
        else:
            mtype = "text"
        return self.create({
            "account_id": account.id, "direction": "outbound",
            "partner_id": partner.id if partner else False, "phone_number": number,
            "message_type": mtype,
            "body": body or (template._render_body_text(record) if template else ""),
            "template_id": template.id if template else False,
            "interactive_payload": interactive or False,
            "automation_rule_id": automation_rule.id if automation_rule else False,
            "attachment_ids": [Command.set(attachments.ids)] if attachments else False,
            "res_model": record._name if record else False,
            "res_id": record.id if record else False,
            "state": "queued",
            "channel_id": conv.channel_id.id if conv.channel_id else False,
        })

    def _get_record(self):
        self.ensure_one()
        if self.res_model and self.res_id and self.res_model in self.env:
            record = self.env[self.res_model].browse(self.res_id).exists()
            return record or None
        return None

    def _deliver(self):
        """Send this outbound message through the Cloud API and store the
        outcome (state, Meta id, failure details) on the record."""
        self.ensure_one()
        client = self.account_id._get_client()
        template = self.template_id
        record = self._get_record()
        number = self.phone_number
        if (template and template.header_type in MEDIA_HEADERS and not self.attachment_ids
                and record and template.report_id):
            self.attachment_ids = [Command.link(template._render_report_attachment(record).id)]
        attachments = self.attachment_ids
        try:
            if self.interactive_payload:
                res = client.send_interactive(number, self.interactive_payload)
            elif template:
                header_media = None
                extra_attachments = attachments
                if attachments and template.header_type in MEDIA_HEADERS:
                    att = attachments[0]
                    _mtype, media_id = self._upload_attachment(client, att)
                    if media_id:
                        header_media = {"type": template.header_type, "id": media_id,
                                        "filename": att.name}
                        extra_attachments = attachments[1:]
                comps = template._render_components(record, header_media=header_media)
                res = client.send_template(number, template.template_name,
                                           template.lang_code, comps)
                for att in extra_attachments:
                    try:
                        self._send_media_attachment(client, number, att)
                    except WaCloudError as exc:
                        _logger.warning("Failed to send attachment alongside template: %s", exc)
            elif attachments:
                _mtype, res = self._send_media_attachment(
                    client, number, attachments[0], caption=self.body or None)
                for att in attachments[1:]:
                    self._send_media_attachment(client, number, att)
            else:
                res = client.send_text(number, self.body or "")
            self.write({
                "wa_message_id": (res.get("messages") or [{}])[0].get("id"),
                "state": "sent", "failure_type": False, "failure_reason": False,
                "is_retryable": False,
            })
        except WaCloudError as exc:
            self.write({
                "state": "failed",
                "failure_type": str(exc.code or ""),
                "failure_reason": str(exc),
                "is_retryable": _is_retryable(exc),
            })

    def _after_delivery(self, post_to_channel=True):
        self.ensure_one()
        conv = self.env["wacloud.conversation"].sudo()._get_or_create(
            self.account_id, self.partner_id, self.phone_number)
        if post_to_channel and conv.channel_id:
            mtype = self.message_type
            channel_body = self.body or (f"[{mtype}]" if mtype != "text" else "[message]")
            conv.channel_id.sudo().message_post(
                body=channel_body, message_type="notification",
                subtype_xmlid="mail.mt_note",
                attachment_ids=self.attachment_ids.ids)
        self._notify_bus(conv)

    # -- real-time bus notification ----------------------------------------
    def _notify_bus(self, conv):
        """Push a real-time notification to authorized WhatsApp UI users so the
        WhatsApp Desktop UI updates instantly without waiting for a poll."""
        self.ensure_one()
        # only WhatsApp users who may see this account's company — notifying
        # the whole group would leak message content across companies.
        # sudo: listing users and group membership, nothing is exposed.
        users = self.env["res.users"].sudo().search([
            ("all_group_ids", "in", self.env.ref("whatsapp_community.whatsapp_community_group_user").id),
            ("company_ids", "in", self.account_id.company_id.id),
        ])
        if not users:
            return
        payload = {
            "conv_id": conv.id,
            "message": {
                "id": self.id,
                "direction": self.direction,
                "body": self.body or "",
                "message_type": self.message_type,
                "state": self.state,
                "timestamp": self.timestamp.isoformat() if self.timestamp else False,
                "partner_name": self.partner_id.name or self.phone_number or "",
                "failure_reason": self.failure_reason or "",
                "attachments": self._format_attachments_for_ui(),
            },
            "conv_snippet": {
                "id": conv.id,
                "last_message_body": self.body or (
                    f"[{self.message_type}]" if self.message_type != "text" else ""),
                "last_message_timestamp": (
                    self.timestamp.isoformat() if self.timestamp else False
                ),
                "last_message_direction": self.direction,
                "last_message_state": self.state,
            },
        }
        Bus = self.env["bus.bus"].sudo()
        for user in users:
            Bus._sendone(user, "wacloud_new_message", payload)

    def _attempt_resend(self):
        """Retry sending this outbound message, shared by the manual Resend
        button and the retry cron."""
        self.ensure_one()
        self.retry_count += 1
        self._deliver()
        if self.state == "sent":
            self.env["wacloud.broadcast.log"].sudo().search(
                [("message_id", "=", self.id), ("state", "=", "failed")],
            ).write({"state": "sent", "failure_reason": False})

    def action_resend(self):
        """Manual resend, exposed as a button on failed/queued messages."""
        for msg in self:
            if msg.direction != "outbound" or msg.state not in ("failed", "queued"):
                raise UserError(self.env._("Only failed or queued outbound messages can be resent."))
            msg._attempt_resend()

    @api.model
    def _cron_send_queued(self):
        """Deliver messages queued by automated triggers. Runs in its own
        transaction after the triggering document was committed, so a
        confirmation that rolls back never leaves a message already sent."""
        batch_size = 200  # one Meta call per message: bound the run
        messages = self.search([("state", "=", "queued"), ("direction", "=", "outbound")],
                               order="id", limit=batch_size + 1)
        if len(messages) > batch_size:
            messages = messages[:batch_size]
            self.env.ref("whatsapp_community.ir_cron_wacloud_send_queued")._trigger()
        Cron = self.env["ir.cron"]
        Cron._commit_progress(remaining=len(messages))
        for msg in messages:
            try:
                rule = msg.automation_rule_id
                record = msg._get_record()
                if rule.attach_document and record and not msg.attachment_ids:
                    pdf = rule._get_pdf_attachment(record)
                    if pdf:
                        msg.attachment_ids = [Command.link(pdf.id)]
                msg._deliver()
                msg._after_delivery(post_to_channel=True)
            except Exception as exc:
                # one broken message (e.g. report rendering error) must not
                # block the rest of the queue on every run
                self.env["ir.cron"]._rollback_progress()
                _logger.exception("wacloud: cannot deliver queued message %s", msg.id)
                msg.write({"state": "failed", "failure_reason": str(exc)[:250],
                           "is_retryable": False})
            Cron._commit_progress(1)

    @api.model
    def _cron_retry_failed(self, max_retries=3):
        """Resend only transient failures (see RETRYABLE_CODES). Manual resend
        stays available for everything else."""
        messages = self.search([
            ("state", "=", "failed"),
            ("is_retryable", "=", True),
            ("direction", "=", "outbound"),
            ("retry_count", "<", max_retries),
        ])
        Cron = self.env["ir.cron"]
        for msg in messages:
            msg._attempt_resend()
            Cron._commit_progress(1)

    # -- inbound -------------------------------------------------------------
    @api.model
    def _store_inbound(self, account, partner, msg, channel=None):
        mtype = msg.get("type", "text")
        body = self._extract_body(msg, mtype)
        rec = self.create({
            "account_id": account.id, "direction": "inbound",
            "partner_id": partner.id if partner else False,
            "phone_number": msg.get("from"), "wa_message_id": msg.get("id"),
            "message_type": mtype if mtype in dict(self._fields["message_type"].selection) else "text",
            "body": body, "state": "received",
            "channel_id": channel.id if channel else account.channel_id.id,
            "timestamp": self._meta_timestamp(msg.get("timestamp")),
        })
        if mtype in MEDIA_TYPES:
            media_id = (msg.get(mtype) or {}).get("id")
            if media_id:
                rec._download_media(account, media_id, mtype)
        return rec

    @api.model
    def _meta_timestamp(self, unix_ts):
        """Meta's event time (unix seconds) as a naive UTC datetime; webhooks
        can arrive late or out of order, the receive time would misorder them."""
        try:
            return datetime.fromtimestamp(int(unix_ts), UTC).replace(tzinfo=None)
        except (TypeError, ValueError, OverflowError):
            return fields.Datetime.now()

    def _extract_body(self, msg, mtype):
        if mtype == "text":
            return (msg.get("text") or {}).get("body", "")
        if mtype == "interactive":
            interactive = msg.get("interactive") or {}
            reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
            return reply.get("title") or reply.get("id") or ""
        if mtype == "button":
            return (msg.get("button") or {}).get("text", "")
        if mtype == "location":
            loc = msg.get("location") or {}
            return loc.get("name") or f"{loc.get('latitude')}, {loc.get('longitude')}"
        if mtype == "contacts":
            names = [(c.get("name") or {}).get("formatted_name", "")
                     for c in msg.get("contacts") or []]
            return ", ".join(filter(None, names))
        if mtype == "reaction":
            return (msg.get("reaction") or {}).get("emoji", "")
        if mtype in MEDIA_TYPES:
            caption = (msg.get(mtype) or {}).get("caption", "")
            if caption:
                return caption
            labels = {
                "image": "📷 Image",
                "document": "📄 Document",
                "video": "🎥 Video",
                "audio": "🎵 Audio",
                "voice": "🎤 Voice Message",
                "sticker": "🎨 Sticker",
            }
            return labels.get(mtype, "[Media]")
        return ""

    def _download_media(self, account, media_id, mtype):
        self.ensure_one()
        if not self.env["ir.config_parameter"].sudo().get_bool("wacloud.log_content", default=True):
            _logger.info("wacloud: media download skipped because wacloud.log_content is disabled")
            return
        _logger.info("wacloud: downloading media %s type=%s for msg %s", media_id, mtype, self.id)
        try:
            client = account._get_client()
            media_info = client.get_media_url(media_id)
            url = media_info.get("url")
            if not url:
                _logger.warning("wacloud: no download URL returned for media %s", media_id)
                return
            content = client.download_media(url)
        except WaCloudError:
            # the message is kept without its file; nothing else depends on it
            _logger.warning("wacloud: failed to download media %s", media_id, exc_info=True)
            return
        mime = media_info.get("mime_type") or ""
        ext_map = {
            "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif",
            "video/mp4": ".mp4", "video/3gpp": ".3gp", "video/webm": ".webm",
            "audio/aac": ".aac", "audio/mp4": ".m4a", "audio/mpeg": ".mp3",
            "audio/ogg": ".ogg", "audio/wav": ".wav",
            "application/pdf": ".pdf",
        }
        filename = f"whatsapp_{media_id}{ext_map.get(mime, '')}"
        att = self.env["ir.attachment"].sudo().create({
            "name": filename,
            "mimetype": mime or "application/octet-stream",
            "raw": content,
            "res_model": self._name,
            "res_id": self.id,
        })
        self.sudo().write({"attachment_ids": [Command.link(att.id)]})
        _logger.info("wacloud: downloaded media %s (attachment %s)", media_id, att.id)

    def _apply_status(self, status):
        """Apply a delivery status. Meta does not guarantee their order (a
        'read' can arrive before 'delivered'): never move a message back."""
        state = status.get("status")
        vals = {}
        progress = {"queued": 0, "sent": 1, "delivered": 2, "read": 3}
        if state == "failed" or (
                state in progress and progress[state] > progress.get(self.state, -1)):
            vals["state"] = state
        if state == "failed":
            err = (status.get("errors") or [{}])[0]
            code = str(err.get("code") or "")
            vals.update(failure_type=code, is_retryable=code in RETRYABLE_CODES,
                        failure_reason=(err.get("error_data") or {}).get("details")
                        or err.get("title"))
        if vals:
            self.write(vals)

    def _post_to_inbox(self):
        """Post inbound message into the account's Discuss channel (live via mail bus)."""
        for m in self.sudo().filtered("channel_id"):
            mm = m.channel_id.sudo().message_post(
                body=m.body or "[media]", author_id=m.partner_id.id or False,
                message_type="comment", subtype_xmlid="mail.mt_comment",
                attachment_ids=m.sudo().attachment_ids.ids)
            m.sudo().mail_message_id = mm.id
