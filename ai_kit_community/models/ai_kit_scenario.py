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
from odoo import fields, models
from odoo.exceptions import UserError


class AiKitScenario(models.Model):
    _name = "ai.kit.scenario"
    _description = "AI Kit Test Scenario"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    assistant_id = fields.Many2one("ai.kit.assistant", required=True, ondelete="cascade", index=True)
    prompt = fields.Text(string="Request", required=True, help="What the assistant is asked in this test.")
    model_id = fields.Many2one(
        "ir.model", string="About A Record Of", ondelete="cascade",
        domain=[("transient", "=", False), ("abstract", "=", False)],
    )
    res_model = fields.Char(related="model_id.model", string="Record Model", store=True)
    res_id = fields.Many2oneReference(
        string="Record ID", model_field="res_model", help="The record sent along with the request.",
    )
    mock_ids = fields.One2many("ai.kit.scenario.mock", "scenario_id", string="Scripted Tool Results")
    check_ids = fields.One2many("ai.kit.scenario.check", "scenario_id", string="Expected Outcome")
    state = fields.Selection(
        selection=[("new", "Not Run"), ("passed", "Passed"), ("failed", "Failed")],
        required=True, default="new", readonly=True, copy=False,
    )
    last_run = fields.Datetime(readonly=True, copy=False)
    last_answer = fields.Text(readonly=True, copy=False)
    run_id = fields.Many2one("ai.kit.run", string="Run", ondelete="set null", readonly=True, copy=False)

    def _mock_results(self):
        """``{tool key: result text}`` standing in for real tool calls during a test run."""
        self.ensure_one()
        # sudo: a test run is carried out as the tester, but its script is configuration.
        return {mock.tool_id.key: mock.result for mock in self.sudo().mock_ids if mock.tool_id}

    def action_run(self):
        """Run each scenario as the current user and compare the outcome with what is expected.

        A test run never changes data: tools that would are only recorded as proposed.
        """
        self.check_access("write")
        for scenario in self:
            record = None
            if scenario.model_id and scenario.res_id:
                if scenario.model_id.model not in self.env:
                    raise UserError(self.env._("The record type of \"%s\" is not available.", scenario.name))
                record = self.env[scenario.model_id.model].browse(scenario.res_id).exists() or None
            run = scenario.assistant_id._run(scenario.prompt, self.env.user, "test", record=record, scenario=scenario)
            scenario._evaluate(run)
        return True

    def _evaluate(self, run):
        self.ensure_one()
        # sudo: reading the bookkeeping of the run this user just made.
        calls = run.message_id.sudo().tool_call_ids
        answer = run.answer or ""
        passed = run.state in ("done", "waiting")
        for check in self.check_ids:
            ok, detail = check._verdict(run, answer, calls)
            check.write({"passed": ok, "detail": detail})
            passed = passed and ok
        self.write({
            "state": "passed" if passed else "failed",
            "last_run": fields.Datetime.now(),
            "last_answer": answer,
            "run_id": run.id,
        })

    def action_open_trace(self):
        self.ensure_one()
        self.check_access("read")
        if not self.run_id.message_id:
            raise UserError(self.env._("Run the scenario first."))
        return self.run_id.message_id.action_open_trace()
