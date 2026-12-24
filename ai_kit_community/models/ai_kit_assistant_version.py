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
from odoo import Command, api, fields, models


class AiKitAssistantVersion(models.Model):
    _name = "ai.kit.assistant.version"
    _description = "AI Kit Assistant Version"
    _order = "number desc, id desc"
    _rec_name = "number"

    assistant_id = fields.Many2one("ai.kit.assistant", required=True, ondelete="cascade", index=True, readonly=True)
    number = fields.Integer(string="Version", required=True, readonly=True)
    note = fields.Char(help="What changed in this version.")
    snapshot = fields.Json(readonly=True)
    instructions = fields.Text(compute="_compute_instructions")

    @api.depends("snapshot")
    def _compute_instructions(self):
        for version in self:
            version.instructions = (version.snapshot or {}).get("instructions") or ""

    def action_restore(self):
        """Put the assistant back to this version; it is published again as a new version."""
        self.ensure_one()
        assistant = self.assistant_id
        vals = {}
        for name, value in (self.snapshot or {}).items():
            field = assistant._fields.get(name)
            if not field:
                continue
            if field.type == "many2many":
                # Records deleted since the version was kept are left out.
                vals[name] = [Command.set(self.env[field.comodel_name].browse(value or []).exists().ids)]
            elif field.type == "many2one":
                vals[name] = self.env[field.comodel_name].browse(value or []).exists().id
            else:
                vals[name] = value
        assistant.write(vals)
        if assistant.state == "published":
            assistant.action_publish()
            assistant.version_ids.sorted("number", reverse=True)[:1].note = self.env._("Restored from version %s", self.number)
        return True
