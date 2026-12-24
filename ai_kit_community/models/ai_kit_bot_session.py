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
from odoo import fields, models


class AiKitBotSession(models.Model):
    _name = "ai.kit.bot.session"
    _description = "AI Kit Public Chat"
    _order = "id desc"
    _rec_name = "visitor_name"

    bot_id = fields.Many2one("ai.kit.bot", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one(related="bot_id.company_id", store=True)
    token = fields.Char(readonly=True, copy=False, index=True, groups="base.group_system")
    source = fields.Selection(
        selection=[("website", "Website"), ("telegram", "Telegram"), ("whatsapp", "WhatsApp")],
        required=True, default="website", readonly=True,
    )
    external_ref = fields.Char(string="Contact Reference", readonly=True)
    address_hash = fields.Char(readonly=True, index=True, groups="base.group_system")
    visitor_name = fields.Char(readonly=True)
    visitor_email = fields.Char(readonly=True)
    state = fields.Selection(
        selection=[("bot", "With The Bot"), ("human", "With A Person"), ("closed", "Closed")],
        required=True, default="bot", readonly=True,
    )
    channel_id = fields.Many2one("discuss.channel", string="Discuss Channel", ondelete="set null", readonly=True, index="btree_not_null")
    lead_ref = fields.Integer(string="Lead ID", readonly=True)
    message_ids = fields.One2many("ai.kit.bot.message", "session_id", string="Messages")

    def _to_client(self, after=0):
        """Messages of the chat newer than ``after``, as shown to the visitor."""
        self.ensure_one()
        return {
            "state": self.state,
            "messages": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content or "",
                    "citations": message.citations or [],
                }
                for message in self.message_ids
                if message.id > after
            ],
        }

    def action_close(self):
        self.write({"state": "closed"})
        return True
