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


class AiKitChannelContact(models.Model):
    _name = "ai.kit.channel.contact"
    _description = "AI Kit Messaging Contact"
    _order = "id desc"

    channel_id = fields.Many2one("ai.kit.channel", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one(related="channel_id.company_id", store=True)
    external_ref = fields.Char(string="Chat Reference", required=True, readonly=True)
    name = fields.Char(readonly=True)
    user_id = fields.Many2one(
        "res.users", string="Linked User", ondelete="set null", readonly=True, index="btree_not_null",
        help="Set when the person sent a valid link code. They then act with this user's rights.",
    )
    conversation_id = fields.Many2one("ai.kit.conversation", ondelete="set null", readonly=True)
    session_id = fields.Many2one(
        "ai.kit.bot.session", string="Public Chat", ondelete="set null", readonly=True, index="btree_not_null",
    )

    _channel_external_uniq = models.Constraint(
        "UNIQUE (channel_id, external_ref)", "This contact already exists on the channel.",
    )

    def action_unlink_user(self):
        self.write({"user_id": False, "conversation_id": False})
        return True
