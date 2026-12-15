# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import AccessError
from odoo.tools import html2plaintext


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    wacloud_account_id = fields.Many2one("wacloud.account", copy=False)
    wacloud_conversation_id = fields.Many2one("wacloud.conversation", copy=False)

    def message_post(self, **kw):
        # Discuss posts through thread.sudo().message_post(), so env.su says
        # nothing about who is posting: an operator reply is a comment authored
        # by the (internal) current user. Inbound messages are posted by the
        # webhook as the public user, or authored by the customer.
        user = self.env.user
        author_id = kw.get("author_id") or user.partner_id.id
        is_wa_reply = bool(
            kw.get("message_type") == "comment"
            and self.wacloud_conversation_id
            and author_id == user.partner_id.id
            and user._is_internal()
        )
        if is_wa_reply:
            conv = self.wacloud_conversation_id.sudo()
            if (not user.has_group("whatsapp_community.whatsapp_community_group_user")
                    or conv.account_id.company_id not in user.company_ids):
                raise AccessError(self.env._(
                    "Only WhatsApp users of %s can reply in this conversation.",
                    conv.account_id.company_id.name))
        message = super().message_post(**kw)
        if is_wa_reply:
            conv = self.wacloud_conversation_id.sudo()
            if conv.phone_number:
                # post_to_channel=False: the operator's comment that triggered
                # this is already visible in the channel — mirroring it back
                # in would duplicate it.
                self.env["wacloud.message"].sudo()._send_outbound(
                    conv.account_id, conv.partner_id, conv.phone_number,
                    body=html2plaintext(message.body or ""),
                    attachments=message.attachment_ids,
                    post_to_channel=False)
        return message
