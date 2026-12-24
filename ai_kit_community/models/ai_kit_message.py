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
from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import html_sanitize

from ..tools.adapters import ChatResult


class AiKitMessage(models.Model):
    _name = "ai.kit.message"
    _description = "AI Kit Message"
    _order = "id"
    _rec_name = "role"

    conversation_id = fields.Many2one("ai.kit.conversation", required=True, ondelete="cascade", index=True)
    role = fields.Selection(
        selection=[("user", "You"), ("assistant", "Assistant")], required=True,
    )
    content = fields.Text()
    state = fields.Selection(
        selection=[
            ("done", "Done"),
            ("pending", "In Progress"),
            ("stopped", "Stopped"),
            ("waiting", "Waiting for Approval"),
            ("error", "Failed"),
        ],
        required=True, default="done",
    )
    error_message = fields.Text()
    context_label = fields.Char(help="Document the question was asked about.")
    context_text = fields.Text(help="Snapshot of the document that was sent with the question.")
    res_model = fields.Char(string="Document Model")
    res_id = fields.Many2oneReference(string="Document", model_field="res_model")
    model_id = fields.Many2one("ai.kit.model", ondelete="set null")
    usage_id = fields.Many2one("ai.kit.usage", ondelete="set null")
    usage_ids = fields.One2many("ai.kit.usage", "message_id", string="Model Calls")
    final_content = fields.Text(help="Text written after the last tool round; replayed as the assistant's closing turn.")
    tool_call_ids = fields.One2many("ai.kit.tool.call", "message_id", string="Actions")
    source_text = fields.Text(help="Knowledge passages that were sent with the question.")
    citations = fields.Json(help="Sources the answer may cite, numbered as in the text.")
    attachment_id = fields.Many2one(
        "ir.attachment", string="File", ondelete="set null", help="File the question was asked about.",
    )
    image_ids = fields.Many2many("ir.attachment", string="Generated Images")
    limit_hit = fields.Selection(
        selection=[("steps", "Step Limit"), ("tokens", "Token Limit"), ("time", "Time Limit")],
        string="Stopped By", readonly=True,
    )
    trace_step_ids = fields.One2many("ai.kit.trace.step", "message_id", string="Model Calls In Detail")
    feedback = fields.Selection(selection=[("up", "Helpful"), ("down", "Not Helpful")], copy=False)
    feedback_reason = fields.Char(copy=False)
    user_id = fields.Many2one(related="conversation_id.user_id", store=True, index=True)
    company_id = fields.Many2one(related="conversation_id.company_id", store=True)

    def _to_client(self):
        return [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content or "",
                "state": message.state,
                "error": message.error_message or False,
                "context_label": message.context_label or False,
                "model": message.model_id.display_name or False,
                "tokens": sum(usages.mapped("total_tokens")),
                "cost": sum(usages.mapped("cost")),
                "currency_id": usages[:1].currency_id.id,
                "tool_calls": message.tool_call_ids._to_client(),
                "feedback": message.feedback or False,
                "citations": message.citations or [],
                "images": [{"id": image.id, "name": image.name} for image in message.image_ids],
            }
            for message in self
            for usages in [message.usage_ids or message.usage_id]
        ]

    def _tool_rounds(self):
        """Neutral messages replaying the tool rounds of this answer."""
        self.ensure_one()
        messages = []
        calls = self.tool_call_ids.sorted(lambda call: (call.round, call.sequence, call.id))
        for round_index in sorted(set(calls.mapped("round"))):
            round_calls = calls.filtered(lambda call: call.round == round_index)
            messages.append({
                "role": "assistant",
                "content": round_calls[0].lead_text or "",
                "tool_calls": [
                    {
                        "id": call.call_ref, "name": call.tool_key,
                        "arguments": call.arguments or {}, "meta": call.provider_meta or {},
                    }
                    for call in round_calls
                ],
            })
            messages.extend(
                {
                    "role": "tool", "tool_call_id": call.call_ref, "name": call.tool_key,
                    "content": call.result or "No result.",
                }
                for call in round_calls
            )
        return messages

    def set_feedback(self, feedback, reason=None):
        """Store the user's verdict on an answer; an empty value clears it."""
        self.ensure_one()
        if self.role != "assistant" or feedback not in ("up", "down", False, None):
            raise UserError(self.env._("Feedback can only be given on an answer."))
        self.write({
            "feedback": feedback or False,
            "feedback_reason": (reason or "").strip()[:500] if feedback == "down" and isinstance(reason, str) else False,
        })
        return True

    def _apply_answer(self, text, state, model, usage, error_message=False):
        self.ensure_one()
        self.write({
            "content": text,
            "state": state,
            "model_id": model.id,
            "usage_id": usage.id,
            "error_message": error_message,
        })

    def _finalize_stream(self, text, status, model_id, usage_event=None, error=None,
                         duration_ms=0, failures=(), final_text=None, requests=1, mask_map=None,
                         tools_rejected=False, limit_hit="", trace=()):
        """Store the outcome of an answer (or of the part written since an approval) and log its usage.

        :param status: ``ok``, ``stopped``, ``waiting`` or ``error``
        :param failures: ``[(model_id, ProviderError)]`` of fallbacks tried before
        :param final_text: text written after the last tool round
        :param mask_map: placeholders of masked personal data to remember for the next turns
        :param tools_rejected: the model refused a request offering tools
        :param limit_hit: ``steps``, ``tokens`` or ``time`` when a limit ended the answer
        :param trace: the model calls of the run, kept when the conversation records traces
        :returns: the client payload of the message
        """
        self.ensure_one()
        engine = self.env["ai.kit.engine"]
        Model = self.env["ai.kit.model"]
        conversation = self.conversation_id
        question = self.search(
            [("conversation_id", "=", conversation.id), ("role", "=", "user"), ("id", "<", self.id)],
            order="id desc", limit=1,
        )
        if mask_map is not None:
            conversation.mask_map = mask_map
        if tools_rejected:
            # sudo: the engine records a capability it just observed; users cannot edit models.
            Model.browse(model_id).sudo().supports_tools = False
        common = {
            "conversation": conversation,
            "message": self,
            "requests": requests,
            "res_model": question.res_model,
            "res_id": question.res_id,
        }
        vals_list = [
            engine._usage_vals(Model.browse(failed_id), "chat", status="error", error=failure, **common)
            for failed_id, failure in failures
        ]
        model = Model.browse(model_id)
        result = ChatResult(**{
            key: (usage_event or {}).get(key, 0)
            for key in ("input_tokens", "output_tokens", "cached_tokens")
        })
        if error and not text:
            vals_list.append(engine._usage_vals(
                model, "chat", status="error", error=error, duration_ms=duration_ms, **common,
            ))
        else:
            prompt_chars = sum(len(m.content or "") + len(m.context_text or "") for m in conversation.message_ids)
            vals_list.append(engine._usage_vals(
                model, "chat", status="ok" if status == "waiting" else status, result=result,
                text=text, prompt_chars=prompt_chars,
                duration_ms=duration_ms, error=error, **common,
            ))
        usage = engine._log_usage(vals_list)[-1:]
        if status == "stopped":
            # Nobody is left to decide on actions proposed just before the user stopped.
            self.tool_call_ids.sudo()._expire()  # sudo: bookkeeping of the user's own calls
        if limit_hit:
            self.limit_hit = limit_hit
        if trace and conversation._records_trace():
            self.env["ai.kit.trace.step"]._record(self, trace)
        previous = self.content or ""
        self.final_content = text if final_text is None else final_text
        self._apply_answer(
            f"{previous}\n\n{text}".strip() if previous else text,
            {"ok": "done"}.get(status, status), model, usage,
            error_message=model.provider_id._error_message(error) if error else False,
        )
        return self._to_client()[0]

    def action_post_to_record(self, body_html, as_note=True):
        """Post an answer on the document it was written about.

        :param body_html: the answer as rendered by the client; sanitised here
        """
        self.ensure_one()
        question = self.search(
            [
                ("conversation_id", "=", self.conversation_id.id),
                ("role", "=", "user"),
                ("id", "<=", self.id),
                ("res_model", "!=", False),
            ],
            order="id desc", limit=1,
        )
        if not question or question.res_model not in self.env:
            raise UserError(self.env._("This answer is not linked to a document."))
        record = self.env[question.res_model].browse(question.res_id).exists()
        if not record or "message_ids" not in record._fields:
            raise UserError(self.env._("This document has no discussion to post to."))
        # html_sanitize strips scripts and unsafe attributes before the body is trusted as markup.
        body = Markup(html_sanitize(body_html or "", strip_classes=True))
        if not body.striptags().strip():
            raise UserError(self.env._("There is nothing to post."))
        record.message_post(
            body=self.env["ai.kit.engine"]._mark_generated(body),
            message_type="comment",
            subtype_xmlid="mail.mt_note" if as_note else "mail.mt_comment",
        )
        return True


    # ------------------------------------------------------------------
    # Trace
    # ------------------------------------------------------------------

    def action_open_trace(self):
        self.ensure_one()
        self.check_access("read")
        return {
            "type": "ir.actions.client",
            "tag": "ai_kit_community.trace",
            "name": self.env._("Trace"),
            "params": {"message_id": self.id},
        }

    def get_trace(self):
        """Every step of this answer in order: model calls and the tool calls they led to."""
        self.ensure_one()
        self.check_access("read")
        Step = self.env["ai.kit.trace.step"]
        # sudo: whoever may read the answer may read its steps; an administrator reading the
        # trace of someone else's run has no access to that person's conversation otherwise.
        message = self.sudo()
        steps = message.trace_step_ids._to_client()
        calls = message.tool_call_ids.sorted(lambda call: (call.round, call.sequence, call.id))
        timeline = []
        for index, step in enumerate(steps):
            timeline.append(step)
            timeline.extend(
                {
                    "kind": "tool",
                    "round": step["round"],
                    "title": call.name,
                    "tool": call.tool_key,
                    "risk": call.risk,
                    "state": call.state,
                    "sent": Step._format_arguments(call.arguments),
                    "received": call.result or "",
                    "duration_ms": call.duration_ms,
                }
                for call in calls.filtered(lambda call: call.round == index)
            )
        if not steps:
            timeline = [
                {
                    "kind": "tool", "round": call.round + 1, "title": call.name, "tool": call.tool_key,
                    "risk": call.risk, "state": call.state, "sent": Step._format_arguments(call.arguments),
                    "received": call.result or "", "duration_ms": call.duration_ms,
                }
                for call in calls
            ]
        question = message.search(
            [("conversation_id", "=", message.conversation_id.id), ("role", "=", "user"), ("id", "<", self.id)],
            order="id desc", limit=1,
        )
        return {
            "assistant": message.conversation_id.assistant_id.name or self.env._("AI Kit"),
            "question": question.content or "",
            "answer": message.content or "",
            "state": message.state,
            "limit_hit": message.limit_hit or False,
            "recorded": bool(steps),
            "steps": timeline,
            "tokens": sum(step.get("tokens", 0) for step in steps),
            "cost": sum(step.get("cost", 0.0) for step in steps),
            "duration_ms": sum(step["duration_ms"] or 0 for step in timeline),
        }
