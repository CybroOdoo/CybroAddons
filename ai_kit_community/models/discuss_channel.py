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
from odoo import models
from odoo.tools import html2plaintext


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def _message_post_after_hook(self, message):
        result = super()._message_post_after_hook(message)
        if not self.env.context.get("ai_kit_bot_relay") and message.message_type == "comment" and message.author_id:
            self._ai_kit_relay_to_visitor(message)
        return result

    def _ai_kit_relay_to_visitor(self, message):
        """Show an operator's message in the public chat this channel took over."""
        # sudo: public chats are bookkeeping rows; the operator is a member of the channel.
        sessions = self.env["ai.kit.bot.session"].sudo().search([
            ("channel_id", "in", self.ids), ("state", "=", "human"),
        ])
        text = html2plaintext(message.body or "").strip()
        if not text or not sessions:
            return
        self.env["ai.kit.bot.message"].sudo().create([
            {"session_id": session.id, "role": "operator", "content": text} for session in sessions
        ])
        for session in sessions:
            self.env["ai.kit.channel"]._push_to_session(session, text)
