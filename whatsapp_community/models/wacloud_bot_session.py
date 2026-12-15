# -*- coding: utf-8 -*-
from odoo import api, fields, models


class WaCloudBotSession(models.Model):
    _name = "wacloud.bot.session"
    _description = "WhatsApp Bot Session"
    _rec_name = "phone_number"

    account_id = fields.Many2one("wacloud.account", index=True)
    company_id = fields.Many2one(related="account_id.company_id", store=True)
    partner_id = fields.Many2one("res.partner")
    phone_number = fields.Char(index=True)
    bot_id = fields.Many2one("wacloud.bot")
    current_menu_id = fields.Many2one("wacloud.bot.menu")
    state = fields.Selection([
        ("active", "Active"), ("handed_off", "Handed off"), ("ended", "Ended"),
    ], default="active")
    message_count = fields.Integer(default=0)
    started_at = fields.Datetime(default=fields.Datetime.now)
    last_interaction_at = fields.Datetime(default=fields.Datetime.now)

    @api.model
    def _get_or_create(self, bot, account, partner, number):
        s = self.search([("account_id", "=", account.id), ("phone_number", "=", number),
                          ("state", "!=", "ended")], limit=1)
        if not s:
            s = self.create({"account_id": account.id, "bot_id": bot.id,
                              "phone_number": number, "partner_id": partner.id if partner else False})
        return s

    def _register_interaction(self):
        """Count the inbound message and stamp it. Must run AFTER the handoff
        timeout check, which measures idle time from the previous message."""
        for s in self:
            s.write({"message_count": s.message_count + 1,
                     "last_interaction_at": fields.Datetime.now()})
