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

USER_GROUP = "ai_kit_community.ai_kit_community_group_user"
MAX_MENTION_LENGTH = 4000


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _message_post_after_hook(self, message):
        result = super()._message_post_after_hook(message)
        self._ai_kit_queue_mentions(message)
        return result

    def _ai_kit_queue_mentions(self, message):
        """Hand a message that mentions an assistant to the job queue, to be answered as its author."""
        user = self.env.user
        if (
            not self or self.env.context.get("ai_kit_no_mention") or not message.partner_ids
            or message.message_type != "comment" or self._name.startswith("ai.kit.")
            or self._name == "discuss.channel" or user._is_public() or not user.has_group(USER_GROUP)
            or message.author_id != user.partner_id
        ):
            return
        # sudo: finding which mentioned contacts stand for an assistant; access is checked when it runs.
        assistants = self.env["ai.kit.assistant"].sudo().search([
            ("partner_id", "in", message.partner_ids.ids), ("mention_enabled", "=", True),
            ("state", "=", "published"),
        ])
        prompt = html2plaintext(message.body or "").strip()[:MAX_MENTION_LENGTH]
        for assistant in assistants:
            if prompt:
                self.env["ai.kit.job"]._enqueue(
                    self.env._("Mention of %s", assistant.name), self._name, self.ids, user,
                    assistant=assistant, prompt=prompt,
                )
