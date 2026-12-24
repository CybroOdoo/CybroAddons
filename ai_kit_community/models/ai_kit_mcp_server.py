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
import json
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..tools import mcp_client
from ..tools.provider_errors import ProviderError


class AiKitMcpServer(models.Model):
    _name = "ai.kit.mcp.server"
    _description = "AI Kit External Tool Server"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", string="Company", help="Leave empty to share with every company.")
    url = fields.Char(string="Address", required=True, help="Address of the server's MCP endpoint.")
    auth_header = fields.Char(string="Credential Header", default="Authorization")
    auth_value = fields.Char(
        string="Credential", groups="ai_kit_community.ai_kit_community_group_admin", copy=False,
        help="Value sent in the credential header, for example \"Bearer abc123\".",
    )
    protocol = fields.Selection(
        selection=[
            ("auto", "Detect"),
            (mcp_client.STATELESS, "Stateless (2026-07-28)"),
            (mcp_client.SESSION, "With sessions (2025-11-25 and earlier)"),
        ],
        required=True, default="auto",
    )
    is_local = fields.Boolean(
        string="Runs Locally", help="Data sent to this server stays on infrastructure you control.",
    )
    timeout = fields.Integer(string="Timeout (s)", default=30)
    tool_ids = fields.One2many("ai.kit.mcp.tool", "server_id", string="Tools")
    state = fields.Selection(
        selection=[("untested", "Not Tested"), ("ok", "Connected"), ("error", "Failed")],
        default="untested", readonly=True, copy=False,
    )
    last_error = fields.Text(readonly=True, copy=False)
    host = fields.Char(compute="_compute_host")

    _timeout_positive = models.Constraint("CHECK (timeout > 0)", "The timeout must be positive.")

    @api.depends("url")
    def _compute_host(self):
        for server in self:
            server.host = urlsplit(server.url or "").netloc or False

    @api.constrains("url")
    def _check_url(self):
        for server in self:
            parts = urlsplit(server.url or "")
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise ValidationError(self.env._("The address must start with http:// or https://."))

    def _auth(self):
        self.ensure_one()
        # sudo: the credential authenticates calls made for users who may not read it;
        # it only goes to the HTTP transport.
        server = self.sudo()
        if server.auth_value and server.auth_header:
            return {server.auth_header.strip(): server.auth_value.strip()}
        return {}

    def _explain(self, error):
        self.ensure_one()
        if isinstance(error, ProviderError):
            return self.env._("Could not reach %(name)s (%(kind)s).", name=self.name, kind=error.kind)
        return self.env._("%(name)s refused the request: %(error)s", name=self.name, error=str(error))

    def action_discover(self):
        """Read the tools the server offers. New ones start switched off."""
        self.ensure_one()
        self.check_access("write")
        try:
            tools, protocol = mcp_client.list_tools(self.url, self._auth(), self.protocol, self.timeout)
        except (ProviderError, mcp_client.McpError) as error:
            self.write({"state": "error", "last_error": str(error)[:1000]})
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {"type": "danger", "message": self._explain(error),
                           "next": {"type": "ir.actions.client", "tag": "soft_reload"}},
            }
        known = {tool.name: tool for tool in self.with_context(active_test=False).tool_ids}
        seen = set()
        new_vals = []
        for described in tools:
            name = str(described["name"])[:128]
            seen.add(name)
            schema = described.get("inputSchema")
            vals = {
                "title": str(described.get("title") or "")[:200] or False,
                "description": str(described.get("description") or "")[:2000],
                "input_schema": schema if isinstance(schema, dict) else {"type": "object", "properties": {}},
                "active": True,
            }
            if name in known:
                tool = known[name]
                # A tool whose description or arguments changed must be looked at again before it is used.
                if tool.enabled and (
                    json.dumps(tool.input_schema, sort_keys=True) != json.dumps(vals["input_schema"], sort_keys=True)
                    or (tool.description or "") != vals["description"]
                ):
                    vals["enabled"] = False
                tool.write(vals)
            else:
                new_vals.append({"server_id": self.id, "name": name, **vals})
        self.env["ai.kit.mcp.tool"].create(new_vals)
        for name, tool in known.items():
            if name not in seen:
                tool.write({"active": False, "enabled": False})
        self.write({"state": "ok", "last_error": False, "protocol": protocol})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "%(total)s tools found, %(new)s new. Switch on the ones assistants may use.",
                    total=len(tools), new=len(new_vals),
                ),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def _call_tool(self, name, arguments):
        """Run a tool of this server; returns ``(text, is_error)``."""
        self.ensure_one()
        # sudo: address and protocol are configuration the calling user need not read.
        server = self.sudo()
        if not server.active:
            raise UserError(self.env._("The server of this tool is switched off."))
        try:
            return mcp_client.call_tool(
                server.url, server._auth(), name, arguments, server.protocol, server.timeout,
            )
        except (ProviderError, mcp_client.McpError) as error:
            raise UserError(server._explain(error)) from error
