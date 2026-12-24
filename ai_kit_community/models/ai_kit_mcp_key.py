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
from odoo.exceptions import UserError

KEY_PREFIX = "aik_"
WINDOW_SECONDS = 60
# Written by the endpoint itself on every request.
BOOKKEEPING_FIELDS = {"window_start", "window_count", "last_used", "conversation_id", "key_hash", "key_hint"}


class AiKitMcpKey(models.Model):
    _name = "ai.kit.mcp.key"
    _description = "AI Kit MCP Access Key"
    _order = "id desc"

    name = fields.Char(required=True, help="Which program uses this key.")
    active = fields.Boolean(default=True)
    user_id = fields.Many2one(
        "res.users", string="Acts As", required=True, ondelete="cascade", index=True,
        default=lambda self: self.env.user,
        help="Everything done with this key is done with this user's access rights.",
    )
    company_id = fields.Many2one(
        "res.company", required=True, ondelete="cascade", default=lambda self: self.env.company,
    )
    key_hash = fields.Char(readonly=True, copy=False, index=True, groups="base.group_system")
    key_hint = fields.Char(string="Key", readonly=True, copy=False, help="First characters of the key.")
    scope = fields.Selection(
        selection=[
            ("read", "Read data"),
            ("write", "Read data and propose changes"),
        ],
        required=True, default="read",
        help="Changes are never carried out directly: each one waits for the user's approval in Odoo.",
    )
    model_ids = fields.Many2many(
        "ir.model", string="Limited To", domain=[("transient", "=", False), ("abstract", "=", False)],
        help="Leave empty to allow every document type the user can reach through the assistant.",
    )
    rate_limit = fields.Integer(string="Requests Per Minute", default=60)
    expiration_date = fields.Date(string="Expires On")
    last_used = fields.Datetime(readonly=True, copy=False)
    window_start = fields.Datetime(readonly=True, copy=False)
    window_count = fields.Integer(readonly=True, copy=False)
    conversation_id = fields.Many2one("ai.kit.conversation", ondelete="set null", readonly=True, copy=False)

    _rate_limit_positive = models.Constraint("CHECK (rate_limit > 0)", "The rate limit must be positive.")

    def unlink(self):
        if any(key.user_id != self.env.user for key in self) and not self.env.user.has_group(
            "ai_kit_community.ai_kit_community_group_admin",
        ):
            raise UserError(self.env._("You can only revoke your own keys."))
        return super().unlink()

    @api.model_create_multi
    def create(self, vals_list):
        keys = super().create(vals_list)
        # Checked here, not in a constraint: constraints run as superuser and could not tell who asks.
        for key in keys:
            self.env["ai.kit.engine"]._check_run_as(key.user_id)
        return keys

    def write(self, vals):
        if vals.keys() - BOOKKEEPING_FIELDS and vals.get("user_id") != self.env.uid:
            # Widening a key that acts as somebody else is as sensitive as creating it.
            for key in self:
                self.env["ai.kit.engine"]._check_run_as(key.user_id)
        result = super().write(vals)
        if "user_id" in vals:
            for key in self:
                self.env["ai.kit.engine"]._check_run_as(key.user_id)
        return result

    @api.model
    def _hash(self, secret):
        return hashlib.sha256((secret or "").encode()).hexdigest()

    def action_generate(self):
        """Create the secret of this key and show it once; only its fingerprint is kept."""
        self.ensure_one()
        self.check_access("write")
        # Holding the secret means acting as the key's user.
        self.env["ai.kit.engine"]._check_run_as(self.user_id)
        secret = KEY_PREFIX + secrets.token_urlsafe(32)
        # sudo: the fingerprint column is reserved to system administrators.
        self.sudo().write({"key_hash": self._hash(secret), "key_hint": secret[:8] + "…"})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "warning",
                "sticky": True,
                "title": self.env._("Copy this key now. It is not shown again."),
                "message": secret,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    @api.model
    def _authenticate(self, secret):
        """Return the usable key matching ``secret``, or an empty recordset."""
        if not secret or not secret.startswith(KEY_PREFIX):
            return self.browse()
        # sudo: the caller is not logged in yet; the key is what identifies it.
        key = self.sudo().search([("key_hash", "=", self._hash(secret))], limit=1)
        if not key or not key.user_id.active or key.user_id.share:
            return self.browse()
        if key.expiration_date and key.expiration_date < fields.Date.context_today(key):
            return self.browse()
        return key

    def _take_request(self):
        """Count one request against the key's limit. Returns the seconds to wait when it is exceeded, else 0."""
        self.ensure_one()
        now = fields.Datetime.now()
        if not self.window_start or now - self.window_start >= timedelta(seconds=WINDOW_SECONDS):
            self.write({"window_start": now, "window_count": 1, "last_used": now})
            return 0
        if self.window_count >= self.rate_limit:
            return max(1, WINDOW_SECONDS - int((now - self.window_start).total_seconds()))
        self.write({"window_count": self.window_count + 1, "last_used": now})
        return 0

    def _message(self):
        """A message of the key's conversation to attach one tool call to."""
        self.ensure_one()
        # sudo: the key and its bookkeeping conversation are maintained by AI Kit for the key's user.
        key = self.sudo()
        if not key.conversation_id:
            key.conversation_id = self.env["ai.kit.conversation"].sudo().create({
                "name": self.env._("MCP: %s", key.name),
                "user_id": key.user_id.id,
                "company_id": key.company_id.id,
                "origin": "mcp",
            })
        return self.env["ai.kit.message"].sudo().create({
            "conversation_id": key.conversation_id.id, "role": "assistant", "state": "done",
        })

    def _allowed_models(self):
        self.ensure_one()
        return set(self.sudo().model_ids.mapped("model"))
