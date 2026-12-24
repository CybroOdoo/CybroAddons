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
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .ai_kit_toolbox import TOOL_DEFS

RISKS = [
    ("read", "Reads data"),
    ("write", "Changes data"),
    ("destructive", "Deletes data"),
    ("external", "Reaches other people or systems"),
]
ALWAYS_ASK_RISKS = ("destructive", "external")


class AiKitTool(models.Model):
    _name = "ai.kit.tool"
    _description = "AI Kit Tool"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    key = fields.Char(string="Technical Name", required=True, readonly=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True, help="What the assistant can do with this tool.")
    risk = fields.Selection(selection=RISKS, compute="_compute_risk", store=True)
    policy = fields.Selection(
        selection=[
            ("auto", "Run without asking"),
            ("ask", "Ask the user first"),
            ("off", "Not available"),
        ],
        string="Approval", required=True, default="ask",
        help="Tools that delete data or reach other people always ask first.",
    )

    _key_uniq = models.Constraint("UNIQUE (key)", "A tool with this technical name already exists.")

    @api.depends("key")
    def _compute_risk(self):
        for tool in self:
            tool.risk = TOOL_DEFS.get(tool.key, {}).get("risk", "write")

    @api.constrains("policy", "risk")
    def _check_policy(self):
        for tool in self:
            if tool.policy == "auto" and tool.risk in ALWAYS_ASK_RISKS:
                raise ValidationError(self.env._(
                    "\"%s\" deletes data or reaches other people: it must ask the user first.", tool.name,
                ))

    @api.model
    def _by_key(self):
        """Return ``{key: tool}`` for the tools the assistant may use."""
        return {
            tool.key: tool
            for tool in self.search([("policy", "!=", "off")])
            if tool.key in TOOL_DEFS
            # Tools of a business pack exist only while its app is installed.
            and TOOL_DEFS[tool.key].get("requires", "base") in self.env
        }
