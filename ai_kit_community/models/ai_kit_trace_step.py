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

from odoo import api, fields, models

MAX_TRACE_TEXT = 30_000


class AiKitTraceStep(models.Model):
    _name = "ai.kit.trace.step"
    _description = "AI Kit Trace Step"
    _order = "message_id, round, id"
    _rec_name = "round"

    message_id = fields.Many2one("ai.kit.message", required=True, ondelete="cascade", index=True, readonly=True)
    conversation_id = fields.Many2one(related="message_id.conversation_id", store=True, index=True)
    user_id = fields.Many2one(related="message_id.conversation_id.user_id", store=True, index=True)
    company_id = fields.Many2one(related="message_id.conversation_id.company_id", store=True)
    round = fields.Integer(string="Step", readonly=True)
    model_id = fields.Many2one("ai.kit.model", ondelete="set null", readonly=True)
    sent = fields.Text(
        string="Sent To The Model", readonly=True,
        help="What was added to the request at this step, as it left: personal data already masked.",
    )
    received = fields.Text(string="Model Answer", readonly=True)
    tool_names = fields.Char(string="Tools Asked For", readonly=True)
    input_tokens = fields.Integer(readonly=True)
    output_tokens = fields.Integer(readonly=True)
    cached_tokens = fields.Integer(readonly=True)
    cost = fields.Float(digits=(16, 6), readonly=True)
    duration_ms = fields.Integer(string="Duration (ms)", readonly=True)

    @api.model
    def _record(self, message, trace):
        """Store the model calls of one answer; ``trace`` comes from the agent loop."""
        Model = self.env["ai.kit.model"]
        offset = len(message.trace_step_ids)
        models_by_id = {
            model.id: model for model in Model.browse({step.get("model_id") for step in trace} - {None, 0}).exists()
        }
        vals_list = []
        for index, step in enumerate(trace):
            usage = step.get("usage") or {}
            model = models_by_id.get(step.get("model_id"), Model)
            tokens = [usage.get(key, 0) for key in ("input_tokens", "output_tokens", "cached_tokens")]
            sent = "\n\n".join(
                f"[{row['role']}]"
                + (f" calls {', '.join(row['tool_calls'])}" if row.get("tool_calls") else "")
                + f"\n{row['content']}"
                for row in step.get("sent") or []
            )
            vals_list.append({
                "message_id": message.id,
                "round": offset + index + 1,
                "model_id": model.id,
                "sent": sent[:MAX_TRACE_TEXT],
                "received": (step.get("text") or "")[:MAX_TRACE_TEXT],
                "tool_names": ", ".join(step.get("calls") or [])[:500] or False,
                "input_tokens": tokens[0],
                "output_tokens": tokens[1],
                "cached_tokens": tokens[2],
                "cost": model._get_cost(tokens[0], tokens[1], tokens[2]) if model else 0.0,
                "duration_ms": step.get("duration_ms") or 0,
            })
        # sudo: trace rows are written by the engine; users only read them.
        return self.sudo().create(vals_list)

    def _to_client(self):
        return [
            {
                "kind": "model",
                "round": step.round,
                "title": step.model_id.display_name or "",
                "sent": step.sent or "",
                "received": step.received or "",
                "tools": step.tool_names or "",
                "tokens": step.input_tokens + step.output_tokens + step.cached_tokens,
                "cost": step.cost,
                "duration_ms": step.duration_ms,
            }
            for step in self
        ]

    @api.model
    def _format_arguments(self, arguments):
        return json.dumps(arguments or {}, ensure_ascii=False, indent=2, default=str)[:MAX_TRACE_TEXT]
