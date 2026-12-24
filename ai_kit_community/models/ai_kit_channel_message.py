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
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class AiKitChannelMessage(models.Model):
    _name = "ai.kit.channel.message"
    _description = "AI Kit Incoming Channel Message"
    _order = "id desc"
    _rec_name = "external_ref"

    channel_id = fields.Many2one("ai.kit.channel", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one(related="channel_id.company_id", store=True)
    external_ref = fields.Char(string="Delivery Reference", required=True, readonly=True)
    sender = fields.Char(required=True, readonly=True)
    sender_name = fields.Char(readonly=True)
    text = fields.Text(readonly=True)
    state = fields.Selection(
        selection=[("new", "Waiting"), ("done", "Answered"), ("failed", "Failed")],
        required=True, default="new", readonly=True,
    )
    error = fields.Char(readonly=True)

    _channel_external_uniq = models.Constraint(
        "UNIQUE (channel_id, external_ref)", "This delivery was already received.",
    )
    # The scheduler only ever looks for the few messages still waiting.
    _state_new_idx = models.Index("(id) WHERE state = 'new'")

    def _process(self):
        """Answer one queued message. ``self`` is a superuser record (scheduler)."""
        self.ensure_one()
        channel = self.channel_id
        Contact = self.env["ai.kit.channel.contact"]
        contact = Contact.search([("channel_id", "=", channel.id), ("external_ref", "=", self.sender)], limit=1)
        if not contact:
            contact = Contact.create({"channel_id": channel.id, "external_ref": self.sender, "name": self.sender_name})
        try:
            with self.env.cr.savepoint():
                reply = channel._reply_to(contact, self.text or "")
        except Exception as error:  # noqa: BLE001 - one bad message must not block the queue
            _logger.exception("AI Kit could not answer channel message %s", self.id)
            self.write({"state": "failed", "error": type(error).__name__})
            channel._send(self.sender, self.env._("Sorry, I could not handle this message."))
            return
        sent = channel._send(self.sender, reply) if reply else True
        # The text is not kept once answered: the conversation holds what is needed.
        self.write({"state": "done" if sent else "failed", "error": False if sent else "send", "text": False})
