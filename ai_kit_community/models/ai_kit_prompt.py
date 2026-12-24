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
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_][a-z0-9_.]*)\s*\}\}", re.IGNORECASE)
COMMAND_RE = re.compile(r"^[a-z0-9_-]{2,30}$")
MAX_VALUE_LENGTH = 2000
MAX_PATH_DEPTH = 4


class AiKitPrompt(models.Model):
    _name = "ai.kit.prompt"
    _description = "AI Kit Prompt"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    content = fields.Text(
        required=True,
        help="Text sent to the assistant. Use {{record.field}}, {{user.name}}, {{company.name}}, "
             "{{today}} and, in the editor, {{selection}}.",
    )
    usage = fields.Selection(
        selection=[("chat", "Assistant"), ("writing", "Editor")],
        string="Used In", required=True, default="chat",
    )
    command = fields.Char(
        string="Slash Command",
        help="Type / followed by this word in the assistant to use the prompt. Lowercase letters, digits, - and _.",
    )
    user_id = fields.Many2one(
        "res.users", string="Owner", ondelete="cascade", index=True,
        default=lambda self: self.env.user,
        help="Leave empty to share the prompt with everyone.",
    )
    is_shared = fields.Boolean(compute="_compute_is_shared", search="_search_is_shared")
    company_id = fields.Many2one("res.company", string="Company")
    model_ids = fields.Many2many(
        "ir.model", string="Suggested On",
        help="The prompt is suggested when one of these documents is open. Leave empty to suggest it everywhere.",
    )

    @api.depends("user_id")
    def _compute_is_shared(self):
        for prompt in self:
            prompt.is_shared = not prompt.user_id

    def _search_is_shared(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        shared = (operator == "=") == value
        return [("user_id", "=" if shared else "!=", False)]

    @api.constrains("command")
    def _check_command(self):
        for prompt in self:
            if prompt.command and not COMMAND_RE.match(prompt.command):
                raise ValidationError(self.env._(
                    "Slash command %s may only contain lowercase letters, digits, - and _ (2 to 30 characters).",
                    prompt.command,
                ))

    @api.model
    def _resolve_path(self, roots, path):
        """Follow ``path`` (``record.partner_id.name``) from one of ``roots`` as the current user."""
        parts = path.lower().split(".")
        if parts[0] not in roots or len(parts) > MAX_PATH_DEPTH + 1:
            return None
        value = roots[parts[0]]
        if not isinstance(value, models.BaseModel):
            return str(value or "") if len(parts) == 1 else None
        engine = self.env["ai.kit.engine"]
        try:
            for name in parts[1:]:
                if not isinstance(value, models.BaseModel) or name not in value._fields:
                    return None
                if engine._is_sensitive_field(value._fields[name]):
                    return ""
                value = value[:1][name] if len(value) > 1 else value[name]
            if isinstance(value, models.BaseModel):
                value = ", ".join(value.mapped("display_name"))
        except AccessError:
            return ""
        return str(value or "")[:MAX_VALUE_LENGTH]

    def _render(self, res_model=None, res_id=None, selection=""):
        """Return the prompt text with its placeholders replaced.

        Unknown placeholders are left as written so the author can spot them.
        """
        self.ensure_one()
        roots = {
            "user": self.env.user,
            "company": self.env.company,
            "today": fields.Date.context_today(self),
            "selection": selection or "",
        }
        if isinstance(res_model, str) and isinstance(res_id, int) and res_id > 0 and res_model in self.env:
            record = self.env[res_model].browse(res_id).exists()
            if record and record.has_access("read"):
                roots["record"] = record

        def replace(match):
            value = self._resolve_path(roots, match.group(1))
            return match.group(0) if value is None else value

        return PLACEHOLDER_RE.sub(replace, self.content or "")

    @api.model
    def get_for_panel(self, usage="chat", res_model=None):
        """Return the prompts to suggest, most specific first."""
        prompts = self.search([("usage", "=", usage)])
        # sudo: ir.model is not readable by regular users; only the technical names of the
        # documents a prompt the user can already read applies to are looked at.
        targets = {prompt.id: set(prompt.sudo().model_ids.mapped("model")) for prompt in prompts}
        matching = prompts.filtered(lambda p: res_model and res_model in targets[p.id])
        generic = prompts.filtered(lambda p: not targets[p.id])
        return [
            {
                "id": prompt.id,
                "name": prompt.name,
                "command": prompt.command or False,
                "is_shared": prompt.is_shared,
                "specific": bool(targets[prompt.id]),
            }
            for prompt in matching | generic
        ]

    def render_for_panel(self, res_model=None, res_id=None, selection=""):
        self.ensure_one()
        return self._render(res_model, res_id, selection)
