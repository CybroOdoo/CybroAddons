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
from odoo.exceptions import AccessError, UserError

from ..tools import agent_loop
from ..tools.chunking import split_text

DEFAULT_HISTORY_LIMIT = 20
# A file longer than this is not sent whole: the passages closest to the question are.
MAX_FILE_CONTEXT = 30_000
FILE_PASSAGES = 12
WORD_RE = re.compile(r"\w{3,}", re.UNICODE)
MAX_TITLE_LENGTH = 60
MAX_MESSAGE_LENGTH = 100_000
# Decide how tools behave (test runs, outside programs): never set by a user.
PROTECTED_FIELDS = {"origin", "scenario_id"}


class AiKitConversation(models.Model):
    _name = "ai.kit.conversation"
    _description = "AI Kit Conversation"
    _order = "is_pinned desc, last_activity desc, id desc"

    name = fields.Char(required=True, default=lambda self: self.env._("New conversation"))
    active = fields.Boolean(default=True)
    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", index=True,
        default=lambda self: self.env.user,
    )
    company_id = fields.Many2one(
        "res.company", required=True, ondelete="cascade", default=lambda self: self.env.company,
    )
    is_pinned = fields.Boolean(string="Pinned")
    model_id = fields.Many2one("ai.kit.model", string="Model", ondelete="set null")
    message_ids = fields.One2many("ai.kit.message", "conversation_id", string="Messages")
    last_activity = fields.Datetime(default=fields.Datetime.now)
    collection_ids = fields.Many2many(
        "ai.kit.collection", string="Knowledge", help="Collections the answers are grounded on.",
    )
    assistant_id = fields.Many2one(
        "ai.kit.assistant", string="Assistant", ondelete="set null", index="btree_not_null",
        help="Custom assistant answering in this conversation. Empty for the general assistant.",
    )
    origin = fields.Selection(
        selection=[
            ("panel", "Assistant Panel"),
            ("schedule", "Schedule"),
            ("automation", "Automation Rule"),
            ("mention", "Mention"),
            ("handoff", "Hand-off"),
            ("mcp", "MCP Client"),
            ("channel", "Messaging Channel"),
            ("test", "Test Run"),
        ],
        required=True, default="panel", readonly=True, index=True,
    )
    scenario_id = fields.Many2one("ai.kit.scenario", ondelete="set null", readonly=True)
    mask_map = fields.Json(
        string="Masked Values", copy=False,
        help="Placeholders that stand for personal data in what was sent to the provider.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(
            vals.get("scenario_id") or vals.get("origin", "panel") != "panel" for vals in vals_list
        ):
            raise AccessError(self.env._("Only AI Kit sets where a conversation comes from."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and PROTECTED_FIELDS & vals.keys():
            raise AccessError(self.env._("Only AI Kit sets where a conversation comes from."))
        return super().write(vals)

    def unlink(self):
        # Messages go first: usage rows point at both a message and its conversation, and
        # PostgreSQL refuses to clear the two links in one statement for rows of the same transaction.
        self.message_ids.unlink()
        return super().unlink()

    # ------------------------------------------------------------------
    # Client API
    # ------------------------------------------------------------------

    def get_messages(self):
        self.ensure_one()
        return self.message_ids._to_client()

    def export_markdown(self):
        """Return the conversation as a Markdown document."""
        self.ensure_one()
        lines = [f"# {self.name}", ""]
        roles = dict(self.env["ai.kit.message"]._fields["role"]._description_selection(self.env))
        for message in self.message_ids:
            lines.append(f"## {roles[message.role]} — {message.create_date}")
            if message.context_label:
                lines.append(f"_{message.context_label}_")
            lines.extend(["", message.content or "", ""])
        return "\n".join(lines)

    def send_message(self, text, model_id=None, context=None, resume=False):
        """Non-streaming turn: used when streaming is unavailable.

        :returns: the client payloads of the new user and assistant messages
        """
        self.ensure_one()
        turn = self._prepare_turn(text, model_id=model_id, context=context, resume=bool(resume))
        Message = self.env["ai.kit.message"]
        assistant = Message.browse(turn["assistant_message_id"])
        toolbox = self.env["ai.kit.toolbox"].with_context(ai_kit_local=turn["local"])

        def execute(round_index, round_text, calls):
            return toolbox._handle_calls(assistant, turn["round_offset"] + round_index, round_text, calls)

        run = agent_loop.run_from_turn(turn, execute, streaming=False)
        for _event in run.events():
            pass
        if run.status == "error" and not run.text and not assistant.tool_call_ids:
            engine = self.env["ai.kit.engine"]
            Model = self.env["ai.kit.model"]
            failures = [*run.failures, (run.model_id, run.error)]
            engine._log_usage_isolated([
                engine._usage_vals(
                    Model.browse(failed_id), "chat", status="error", error=failure, conversation=self,
                    res_model=turn["res_model"], res_id=turn["res_id"],
                )
                for failed_id, failure in failures
            ])
            raise UserError(Model.browse(run.model_id).provider_id._error_message(run.error))
        assistant._finalize_stream(
            run.text, run.status, run.model_id, usage_event=run.usage, error=run.error,
            duration_ms=run.duration_ms, failures=run.failures, final_text=run.final_text,
            requests=run.requests, mask_map=run.masker.mapping if run.masker else None,
            tools_rejected=run.tools_rejected, limit_hit=run.limit_hit, trace=run.trace,
        )
        messages = assistant if resume else Message.browse(turn["user_message_id"]) | assistant
        return {"title": self.name, "messages": messages._to_client(), "warning": turn["warning"]}

    def generate_image(self, prompt):
        """Create an image in this conversation (or a new one) and return the two new messages."""
        conversation = self or self.create({})
        conversation.ensure_one()
        prompt = prompt.strip() if isinstance(prompt, str) else ""
        Message = self.env["ai.kit.message"]
        image = self.env["ai.kit.media"]._generate_image(prompt, conversation, conversation=conversation)
        question = Message.create({"conversation_id": conversation.id, "role": "user", "content": prompt})
        if len(conversation.message_ids) == 1:
            conversation.name = prompt.splitlines()[0][:MAX_TITLE_LENGTH]
        answer = Message.create({
            "conversation_id": conversation.id,
            "role": "assistant",
            "content": self.env._("Here is the image. It is saved in this conversation."),
            "image_ids": [fields.Command.link(image.id)],
        })
        conversation.last_activity = fields.Datetime.now()
        return {
            "conversation_id": conversation.id,
            "title": conversation.name,
            "messages": (question | answer)._to_client(),
        }

    # ------------------------------------------------------------------
    # Turn preparation
    # ------------------------------------------------------------------

    def _bind_assistant(self, assistant_id=None):
        """Return the conversation's assistant, attaching the one asked for to a conversation that just started."""
        self.ensure_one()
        if not self.assistant_id and not self.message_ids and isinstance(assistant_id, int) \
                and not isinstance(assistant_id, bool) and assistant_id > 0:
            # search, not browse: an assistant the user may not use is ignored.
            self.assistant_id = self.env["ai.kit.assistant"].search([("id", "=", assistant_id)])
        assistant = self.assistant_id
        if assistant and not assistant.has_access("read"):
            raise UserError(self.env._("You no longer have access to the assistant of this conversation."))
        if assistant and assistant.state != "published" and self.origin != "test":
            raise UserError(self.env._("The assistant \"%s\" is not published.", assistant.name))
        return assistant

    def _records_trace(self):
        """Whether the model calls of this conversation are kept step by step."""
        self.ensure_one()
        return self.origin != "panel" or self.env.company.ai_kit_trace_chats

    def _history_limit(self):
        # sudo: system parameter read on behalf of every user.
        limit = self.env["ir.config_parameter"].sudo().get_int(
            "ai_kit_community.history_limit", DEFAULT_HISTORY_LIMIT,
        )
        return max(2, limit)

    def _knowledge_mode(self):
        self.ensure_one()
        if not self.collection_ids:
            return None
        return "strict" if any(self.collection_ids.mapped("is_strict")) else "open"

    def _provider_messages(self, with_tools=False, model=None):
        """Build the neutral message list sent to the provider for the next answer.

        :param with_tools: the tool definitions offered with the request, or just whether there are any
        :param model: the model that will answer; decides whether a file is sent as it is
        """
        self.ensure_one()
        engine = self.env["ai.kit.engine"]
        media = self.env["ai.kit.media"]
        history = self.message_ids.filtered(
            lambda m: (m.role == "user" and m.content)
            or (m.state in ("done", "stopped", "waiting") and (m.content or m.tool_call_ids))
            # The answer being resumed after an approval: its tool rounds are part of the history.
            or (m.state == "pending" and m.tool_call_ids)
        )[-self._history_limit():]
        # A conversation sent to a provider must start with a user turn.
        while history and history[0].role != "user":
            history = history[1:]
        offered = {tool["name"] for tool in with_tools} if isinstance(with_tools, list) else set()
        knowledge = self._knowledge_mode() or ("open" if "search_knowledge" in offered else None)
        messages = [{"role": "system", "content": engine._system_prompt(
            "chat", with_tools=bool(with_tools), knowledge=knowledge, assistant=self.assistant_id,
        )}]
        last_question = history.filtered(lambda m: m.role == "user")[-1:]
        for message in history:
            if message.role == "assistant" and message.tool_call_ids:
                messages.extend(message._tool_rounds())
                if message.final_content:
                    messages.append({"role": "assistant", "content": message.final_content})
                continue
            content = message.content
            files = None
            if message.role == "user":
                content = engine._wrap_context(message.context_text, content, message.source_text)
                attachment = message.attachment_id
                # Only the question being answered carries the picture: sending it with every turn would cost too much.
                if message == last_question and attachment and model and not message.context_text:
                    # Checked again here: a message can be written with any file its author may read.
                    self._check_file_allowed(attachment, model)
                    files = media._file_input(attachment, model).get("files")
            if messages[-1]["role"] == message.role and "tool_calls" not in messages[-1] and not files:
                messages[-1]["content"] += f"\n\n{content}"
            else:
                messages.append({"role": message.role, "content": content})
                if files:
                    messages[-1]["files"] = files
        return messages

    def _check_file_allowed(self, attachment, model):
        """Raise unless the user may read ``attachment`` and the data rules let ``model`` see it."""
        attachment.check_access("read")
        model_name = attachment.res_model or ""
        if model_name.startswith("ai.kit.") or (
            model_name in self.env and self.env["ai.kit.engine"].with_context(
                ai_kit_local=self.env["ai.kit.engine"]._is_local_chain(model),
            )._blocked_fields(model_name)[0]
        ):
            raise UserError(self.env._("Files of this document are excluded from AI."))

    def _file_context(self, attachment_id, question, model):
        """Describe the file a question is asked about.

        :returns: ``(attachment, label, text)``; the text is empty when the model looks at the file itself
        """
        attachment = self.env["ir.attachment"].browse(attachment_id).exists()
        if not attachment:
            raise UserError(self.env._("This file no longer exists."))
        self._check_file_allowed(attachment, model)
        label = self.env._("File: %s", attachment.name)
        given = self.env["ai.kit.media"]._file_input(attachment, model)
        if "files" in given:
            return attachment, label, ""
        text = given["text"]
        if len(text) > MAX_FILE_CONTEXT:
            words = set(WORD_RE.findall(question.lower()))
            passages = split_text(text)
            best = sorted(
                range(len(passages)),
                key=lambda index: (-len(words & set(WORD_RE.findall(passages[index].lower()))), index),
            )[:FILE_PASSAGES]
            text = "\n\n[…]\n\n".join(passages[index] for index in sorted(best))
            label = self.env._("File (most relevant parts): %s", attachment.name)
        return attachment, label, f"File name: {attachment.name}\n\n{text}"

    def _sources(self, question):
        """Search the conversation's collections; returns ``(text for the model, citations)``."""
        passages = self.collection_ids._retrieve(question)
        citations = []
        blocks = []
        for index, passage in enumerate(passages, start=1):
            blocks.append(f"[{index}] {passage['title']}\n{passage['content']}")
            citations.append(self.env["ai.kit.toolbox"]._citation(index, passage))
        if not blocks:
            return self.env._("No passage of the knowledge collections matches this question."), []
        return "\n\n".join(blocks), citations

    def _prepare_turn(self, text, model_id=None, context=None, regenerate=False, resume=False):
        """Record the user's message and everything needed to produce the answer.

        The returned dictionary only holds plain values so the answer can be
        streamed after the request transaction is over.
        """
        self.ensure_one()
        engine = self.env["ai.kit.engine"]
        context = context or {}
        assistant = self._bind_assistant(context.get("assistant_id"))
        status = engine._check_allowed("chat", assistant)
        Message = self.env["ai.kit.message"]
        model = engine._select_model(
            "chat",
            # An assistant built for a model keeps it, whatever the panel's picker says.
            assistant.model_id
            or (self.env["ai.kit.model"].browse(model_id).exists() if isinstance(model_id, int) and model_id > 0
                else self.model_id),
        )
        local = engine._is_local_chain(model)
        engine = engine.with_context(ai_kit_local=local)
        assistant_message = Message
        if resume:
            assistant_message = self.message_ids[-1:]
            if assistant_message.role != "assistant" or assistant_message.state != "waiting":
                raise UserError(self.env._("There is nothing to continue."))
            if any(call.state == "pending" for call in assistant_message.tool_call_ids):
                raise UserError(self.env._("Approve or reject the pending actions first."))
            assistant_message.state = "pending"
            user_message = self.message_ids.filtered(lambda m: m.role == "user")[-1:]
        else:
            # Actions left undecided are closed: the conversation moves on without them.
            waiting = self.message_ids.filtered(lambda m: m.state == "waiting")
            # sudo: bookkeeping of the user's own undecided calls.
            waiting.tool_call_ids.sudo()._expire()
            waiting.state = "done"
        if resume:
            pass
        elif regenerate:
            last = self.message_ids[-1:]
            if last.role == "assistant":
                if any(call.risk != "read" and call.state == "done" for call in last.tool_call_ids):
                    raise UserError(self.env._(
                        "This answer changed data. Undo its actions first, or ask a new question.",
                    ))
                last.unlink()
            user_message = self.message_ids[-1:]
            if user_message.role != "user":
                raise UserError(self.env._("There is no question to answer again."))
        else:
            text = text.strip() if isinstance(text, str) else ""
            if not text:
                raise UserError(self.env._("Type a message first."))
            if len(text) > MAX_MESSAGE_LENGTH:
                raise UserError(self.env._("This message is too long."))
            collection_ids = [
                value for value in context.get("collection_ids") or []
                if isinstance(value, int) and not isinstance(value, bool)
            ] if isinstance(context.get("collection_ids"), list) else []
            if assistant:
                collection_ids = assistant.collection_ids.ids
            # search, not browse: collections the user may not read are dropped.
            self.collection_ids = self.env["ai.kit.collection"].search([("id", "in", collection_ids)])
            attachment = self.env["ir.attachment"]
            attachment_id = context.get("attachment_id")
            if isinstance(attachment_id, int) and not isinstance(attachment_id, bool) and attachment_id > 0:
                attachment, label, context_text = self._file_context(attachment_id, text, model)
            else:
                label, context_text = engine._build_record_context(
                    context.get("res_model"), context.get("res_id"),
                    include_thread=context.get("include_thread", True),
                )
            source_text, citations = self._sources(text) if self.collection_ids else (False, [])
            user_message = Message.create({
                "attachment_id": attachment.id,
                "source_text": source_text,
                "citations": citations,
                "conversation_id": self.id,
                "role": "user",
                "content": text,
                "context_label": label,
                "context_text": context_text,
                "res_model": context.get("res_model") if context_text and not attachment else False,
                "res_id": context.get("res_id") if context_text and not attachment else False,
            })
            if len(self.message_ids) == 1:
                self.name = text.splitlines()[0][:MAX_TITLE_LENGTH]
        self.write({"model_id": model.id, "last_activity": fields.Datetime.now()})
        if not assistant_message:
            assistant_message = Message.create({
                "conversation_id": self.id,
                "role": "assistant",
                "state": "pending",
                "model_id": model.id,
                # The answer starts with the sources found for its question; tools may add more.
                "citations": user_message.citations or [],
            })
        tools = []
        if self.env.company.ai_kit_tools_enabled and model.supports_tools:
            tools = self.env["ai.kit.toolbox"]._get_tool_specs(assistant)
        mask = engine._mask_settings(model)
        mask["mapping"] = self.mask_map or {}
        limits = engine._loop_limits()
        if assistant:
            limits = {
                "max_steps": max(1, assistant.max_steps or limits["max_steps"]),
                "max_tokens": max(0, assistant.max_run_tokens or limits["max_tokens"]),
            }
        return {
            "tools": tools,
            "limits": limits,
            "mask": mask,
            "local": local,
            "resume": bool(resume),
            "round_offset": max(assistant_message.tool_call_ids.mapped("round"), default=-1) + 1,
            "conversation_id": self.id,
            "title": self.name,
            "user_message_id": user_message.id,
            "assistant_message_id": assistant_message.id,
            "model_id": model.id,
            "specs": [candidate._get_call_spec(self.env.user) for candidate in model._fallback_chain()],
            "messages": self._provider_messages(with_tools=tools, model=model),
            "res_model": user_message.res_model or False,
            "res_id": user_message.res_id or False,
            "warning": self._budget_warning(status),
        }

    @api.model
    def _budget_warning(self, status):
        if status["state"] != "warning":
            return False
        return self.env._(
            "%(percent)d%% of the AI budget \"%(budget)s\" is used.",
            percent=int(status["percent"]), budget=status["budget"],
        )
