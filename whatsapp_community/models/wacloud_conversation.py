# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class WaCloudConversation(models.Model):
    _name = "wacloud.conversation"
    _description = "WhatsApp Conversation Window"
    _rec_name = "phone_number"
    _uniq_acc_phone = models.Constraint(
        "unique(account_id, phone_number)",
        "One conversation per number per account.",
    )

    account_id = fields.Many2one("wacloud.account", required=True, index=True)
    company_id = fields.Many2one(related="account_id.company_id", store=True)
    partner_id = fields.Many2one("res.partner", index=True)
    phone_number = fields.Char(required=True, index=True)
    channel_id = fields.Many2one("discuss.channel", copy=False, readonly=True)
    last_inbound_at = fields.Datetime()
    window_expires_at = fields.Datetime(compute="_compute_window", store=True)
    is_window_open = fields.Boolean(compute="_compute_window", store=True)
    message_count = fields.Integer(default=0)

    @api.depends("last_inbound_at")
    def _compute_window(self):
        now = fields.Datetime.now()
        for c in self:
            c.window_expires_at = (c.last_inbound_at + timedelta(hours=24)
                                    if c.last_inbound_at else False)
            c.is_window_open = bool(c.window_expires_at and c.window_expires_at > now)

    def _ensure_channel(self):
        """One Discuss channel per (account, contact) pair, so a whole
        contact's history — both directions — lives in a single thread
        instead of every contact sharing the account's one channel."""
        Channel = self.env["discuss.channel"].sudo()
        # Restrict to WhatsApp users: a plain channel defaults to "all
        # employees", which would let anyone read and (through the
        # message_post bridge) write to customers.
        group = self.env.ref("whatsapp_community.whatsapp_community_group_user")
        for conv in self.filtered(lambda c: not c.channel_id):
            label = conv.partner_id.name or conv.phone_number
            conv.channel_id = Channel.create({
                "name": f"WhatsApp: {label} ({conv.account_id.name})",
                "channel_type": "channel",
                "group_public_id": group.id,
                "wacloud_conversation_id": conv.id,
            })
            if conv.account_id.operator_ids:
                conv.channel_id._add_members(users=conv.account_id.operator_ids)

    @api.model
    def _get_or_create(self, account, partner, number):
        conv = self.search([("account_id", "=", account.id),
                             ("phone_number", "=", number)], limit=1)
        if not conv:
            conv = self.create({"account_id": account.id, "phone_number": number,
                                 "partner_id": partner.id if partner else False})
        conv._ensure_channel()
        return conv

    def action_open_channel(self):
        self.ensure_one()
        self._ensure_channel()
        return {
            "type": "ir.actions.client",
            "tag": "mail.action_discuss",
            "context": {"active_id": f"discuss.channel_{self.channel_id.id}"},
        }

    @api.model
    def _touch(self, account, partner, number):
        conv = self._get_or_create(account, partner, number)
        vals = {
            "last_inbound_at": fields.Datetime.now(),
            "message_count": conv.message_count + 1,
        }
        if partner and not conv.partner_id:
            vals["partner_id"] = partner.id
        conv.write(vals)
        return conv

    @api.model
    def _is_window_open_for(self, account, number):
        conv = self.search([("account_id", "=", account.id),
                             ("phone_number", "=", number)], limit=1)
        # evaluate live: the stored is_window_open is only refreshed by cron
        return bool(conv.window_expires_at and conv.window_expires_at > fields.Datetime.now())

    def action_open_lead(self):
        """Open the linked CRM lead, or open a pre-filled new lead form."""
        self.ensure_one()
        if "crm.lead" not in self.env:
            return False
        lead = self.env["crm.lead"].sudo().search([
            ("wacloud_conv_id", "=", self.id),
        ], limit=1)
        if not lead and self.partner_id:
            lead = self.env["crm.lead"].sudo().search([
                ("wacloud_account_id", "=", self.account_id.id),
                ("partner_id", "=", self.partner_id.id),
            ], limit=1)
        if lead:
            return {
                "type": "ir.actions.act_window",
                "res_model": "crm.lead",
                "res_id": lead.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("New WhatsApp Lead"),
            "res_model": "crm.lead",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_partner_id": self.partner_id.id if self.partner_id else False,
                "default_phone": self.phone_number,
                "default_wacloud_account_id": self.account_id.id,
                "default_wacloud_conv_id": self.id,
                "default_name": self.env._("WhatsApp Enquiry — %s", self.partner_id.name or self.phone_number),
            },
        }
