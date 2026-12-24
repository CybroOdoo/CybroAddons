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
import secrets
from datetime import timedelta

from odoo import api, fields, models

LINK_CODE_MINUTES = 15
STYLE_INSTRUCTIONS = {
    "concise": "Keep answers short and to the point.",
    "balanced": "",
    "detailed": "Give thorough answers with the reasoning and relevant detail.",
}


class AiKitUserSetting(models.Model):
    _name = "ai.kit.user.setting"
    _description = "AI Kit User Preferences"
    _rec_name = "user_id"

    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", index=True,
        default=lambda self: self.env.user,
    )
    response_style = fields.Selection(
        selection=[("concise", "Concise"), ("balanced", "Balanced"), ("detailed", "Detailed")],
        string="Answer Length", required=True, default="balanced",
    )
    lang_id = fields.Many2one(
        "res.lang", string="Answer Language",
        help="Leave empty to answer in the language of your question.",
    )
    custom_instructions = fields.Text(
        string="Personal Instructions",
        help="Added to every request you make, for example your role or how you like answers formatted.",
    )
    model_id = fields.Many2one("ai.kit.model", string="Preferred Chat Model", ondelete="set null")

    link_code_hash = fields.Char(copy=False, groups="base.group_system")
    link_code_expiry = fields.Datetime(copy=False, groups="base.group_system")

    _user_uniq = models.Constraint("UNIQUE (user_id)", "Preferences already exist for this user.")

    @api.model
    def _get_for_user(self):
        return self.search([("user_id", "=", self.env.uid)], limit=1)

    @api.model
    def action_open_mine(self):
        """Open the current user's preferences, creating them on first use."""
        setting = self._get_for_user() or self.create({})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("My AI Preferences"),
            "res_model": self._name,
            "res_id": setting.id,
            "views": [(False, "form")],
            "target": "new",
        }

    def _get_instructions(self):
        """Return the system-prompt lines derived from these preferences."""
        if not self:
            return []
        self.ensure_one()
        lines = []
        if STYLE_INSTRUCTIONS[self.response_style]:
            lines.append(STYLE_INSTRUCTIONS[self.response_style])
        if self.lang_id:
            lines.append(f"Always answer in {self.lang_id.name}.")
        if self.custom_instructions:
            lines.append(f"The user gave these personal preferences:\n{self.custom_instructions}")
        return lines

    # ------------------------------------------------------------------
    # Linking a messaging account
    # ------------------------------------------------------------------

    @api.model
    def _hash_code(self, code):
        return hashlib.sha256((code or "").strip().upper().encode()).hexdigest()

    def action_link_code(self):
        """Create a one-time code the user sends to a messaging bot to link it to their account."""
        self.ensure_one()
        if self.user_id != self.env.user:
            return False
        code = secrets.token_hex(8).upper()
        # sudo: the fingerprint columns are reserved to system administrators.
        self.sudo().write({
            "link_code_hash": self._hash_code(code),
            "link_code_expiry": fields.Datetime.now() + timedelta(minutes=LINK_CODE_MINUTES),
        })
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "info",
                "sticky": True,
                "title": self.env._("Send this to the bot within %s minutes", LINK_CODE_MINUTES),
                "message": f"/link {code}",
            },
        }

    @api.model
    def _redeem_link_code(self, code):
        """Return the user a valid code belongs to and burn the code; empty when it is not valid."""
        if not code:
            return self.env["res.users"]
        # sudo: the code is presented by an anonymous messaging contact.
        setting = self.sudo().search([
            ("link_code_hash", "=", self._hash_code(code)), ("link_code_expiry", ">=", fields.Datetime.now()),
        ], limit=1)
        setting.write({"link_code_hash": False, "link_code_expiry": False})
        user = setting.user_id
        return user if user.active and not user.share else self.env["res.users"]
