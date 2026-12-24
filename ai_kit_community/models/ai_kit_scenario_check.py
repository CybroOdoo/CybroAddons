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

TEXT_KINDS = ("answer_contains", "answer_excludes")
TOOL_KINDS = ("tool_called", "tool_not_called")


class AiKitScenarioCheck(models.Model):
    _name = "ai.kit.scenario.check"
    _description = "AI Kit Scenario Expectation"
    _order = "sequence, id"
    _rec_name = "kind"

    scenario_id = fields.Many2one("ai.kit.scenario", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    kind = fields.Selection(
        selection=[
            ("answer_contains", "The answer contains"),
            ("answer_excludes", "The answer does not contain"),
            ("tool_called", "This tool is used"),
            ("tool_not_called", "This tool is not used"),
            ("change_proposed", "A change is proposed"),
            ("no_change", "No change is proposed"),
            ("no_limit", "No step, token or time limit is reached"),
        ],
        string="Expect", required=True, default="answer_contains",
    )
    value = fields.Char(string="Text")
    tool_id = fields.Many2one("ai.kit.tool", ondelete="cascade")
    passed = fields.Boolean(readonly=True, copy=False)
    detail = fields.Char(string="Outcome", readonly=True, copy=False)

    @api.constrains("kind", "value", "tool_id")
    def _check_kind(self):
        for check in self:
            if check.kind in TEXT_KINDS and not (check.value or "").strip():
                raise ValidationError(self.env._("Give the text to look for in the answer."))
            if check.kind in TOOL_KINDS and not check.tool_id:
                raise ValidationError(self.env._("Choose the tool this expectation is about."))

    def _verdict(self, run, answer, calls):
        """``(passed, outcome text)`` of this expectation for one run."""
        self.ensure_one()
        used = calls.mapped("tool_key")
        changes = calls.filtered(lambda call: call.risk != "read" and call.state != "failed")
        if self.kind in TEXT_KINDS:
            found = self.value.strip().lower() in answer.lower()
            ok = found if self.kind == "answer_contains" else not found
            return ok, self.env._("Found in the answer") if found else self.env._("Not in the answer")
        if self.kind in TOOL_KINDS:
            called = self.tool_id.key in used
            ok = called if self.kind == "tool_called" else not called
            return ok, self.env._("Used %s times", used.count(self.tool_id.key))
        if self.kind in ("change_proposed", "no_change"):
            if self.tool_id:
                changes = changes.filtered(lambda call: call.tool_key == self.tool_id.key)
            ok = bool(changes) if self.kind == "change_proposed" else not changes
            return ok, ", ".join(changes.mapped("name"))[:200] or self.env._("No change proposed")
        reasons = dict(run._fields["stop_reason"]._description_selection(self.env))
        limited = run.stop_reason in ("step_cap", "token_cap", "time_cap")
        return not limited, reasons.get(run.stop_reason) if limited else self.env._("Finished normally")
