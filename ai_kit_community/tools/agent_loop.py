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
"""Bounded loop between a model and the tools it may call.

One run answers one user turn: the model is called, the tools it asks for are
handed to a callback, their results go back to the model, and so on until the
model answers in plain text, an action needs the user's approval, or a limit
is reached. Nothing here touches the database.
"""
import time
from dataclasses import dataclass

from . import chat_runner, provider_errors
from .masking import Masker, StreamUnmasker
from .provider_errors import ProviderError

STEP_LIMIT_NOTE = "\n\n_I stopped here because the step limit for one answer was reached._"
TOKEN_LIMIT_NOTE = "\n\n_I stopped here because the token limit for one answer was reached._"
TIME_LIMIT_NOTE = "\n\n_I stopped here because the time limit for one answer was reached._"


@dataclass
class Limits:
    max_steps: int = 8
    max_seconds: int = 180
    max_tokens: int = 0


def run_from_turn(turn, execute, streaming=True):
    """Build the :class:`AgentRun` of a turn prepared by ``ai.kit.conversation``."""
    mask = turn["mask"]
    return AgentRun(
        turn["specs"], turn["messages"], tools=turn["tools"], execute=execute,
        limits=Limits(max_steps=turn["limits"]["max_steps"], max_tokens=turn["limits"]["max_tokens"]),
        masker=Masker(mask["mapping"], mask["patterns"]) if mask["enabled"] else None,
        streaming=streaming,
    )


class AgentRun:
    """State and outcome of one run.

    :param specs: the model to call followed by its fallbacks
    :param messages: neutral conversation to start from
    :param tools: neutral tool definitions; empty for a plain answer
    :param execute: ``execute(round_index, round_text, calls)`` returning
        ``(tool_messages, client_payloads, waiting)``
    :param masker: optional :class:`~.masking.Masker`
    :param streaming: ask providers for a streamed answer when they support it
    """

    def __init__(self, specs, messages, tools=None, execute=None, limits=None, masker=None, streaming=True):
        self.specs = list(specs)
        self.messages = list(messages)
        self.tools = list(tools or []) if execute else []
        self.execute = execute
        self.limits = limits or Limits()
        self.masker = masker
        self.streaming = streaming
        self.parts = []
        self.final_text = ""
        self.status = "ok"
        self.error = None
        self.failures = []
        self.model_id = self.specs[0].model_id if self.specs else 0
        self.usage = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
        self.requests = 0
        self.tools_rejected = False
        self.limit_hit = ""
        self.trace = []
        self.started = time.monotonic()
        self._spec = None

    @property
    def text(self):
        return "".join(self.parts)

    @property
    def duration_ms(self):
        return int((time.monotonic() - self.started) * 1000)

    def _provider_events(self, spec, messages, tools):
        if self.streaming and spec.supports_stream:
            yield from chat_runner.stream(spec, messages, tools=tools)
            return
        result = chat_runner.complete(spec, messages, tools=tools)
        if result.text:
            yield {"type": "delta", "text": result.text}
        yield from result.tool_calls
        yield {
            "type": "usage",
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cached_tokens": result.cached_tokens,
        }

    def _round(self, messages):
        """Yield the events of one model call, choosing the model on the first call."""
        outgoing = self.masker.mask_messages(messages) if self.masker else messages
        candidates = [self._spec] if self._spec else self.specs
        for index, spec in enumerate(candidates):
            self.model_id = spec.model_id
            tools = self.tools
            yielded = False
            while True:
                try:
                    self.requests += 1
                    for event in self._provider_events(spec, outgoing, tools or None):
                        yielded = True
                        yield event
                    self._spec = spec
                    return
                except ProviderError as error:
                    if tools and not yielded and error.kind == provider_errors.BAD_REQUEST:
                        # Some models refuse any request that offers tools: answer without them.
                        tools = []
                        self.tools = []
                        self.tools_rejected = True
                        continue
                    if yielded or index == len(candidates) - 1:
                        raise
                    self.failures.append((spec.model_id, error))
                    break

    def _outgoing(self, messages):
        return self.masker.mask_messages(messages) if self.masker else messages

    def _over_limit(self, step):
        if step >= self.limits.max_steps:
            self.limit_hit = "steps"
            return STEP_LIMIT_NOTE
        if time.monotonic() - self.started > self.limits.max_seconds:
            self.limit_hit = "time"
            return TIME_LIMIT_NOTE
        if self.limits.max_tokens and sum(self.usage.values()) > self.limits.max_tokens:
            self.limit_hit = "tokens"
            return TOKEN_LIMIT_NOTE
        return ""

    def _record_round(self, sent, round_text, calls, usage, started):
        """Remember one model call for the trace: what was sent since the previous call and what came back."""
        self.trace.append({
            "model_id": self.model_id,
            "sent": [
                {"role": message["role"], "content": message.get("content") or "", **(
                    {"tool_calls": [call["name"] for call in message["tool_calls"]]}
                    if message.get("tool_calls") else {}
                )}
                for message in sent
            ],
            "text": round_text,
            "calls": [call["name"] for call in calls],
            "usage": dict(usage or {}),
            "duration_ms": int((time.monotonic() - started) * 1000),
        })

    def events(self):
        """Yield ``delta`` and ``tools`` events for the client; the outcome is left on ``self``."""
        messages = list(self.messages)
        step = 0
        traced = 0
        while True:
            round_started = time.monotonic()
            round_parts = []
            calls = []
            round_usage = None
            unmasker = StreamUnmasker(self.masker) if self.masker else None
            try:
                for event in self._round(messages):
                    if event["type"] == "delta":
                        text = unmasker.feed(event["text"]) if unmasker else event["text"]
                        if text:
                            round_parts.append(text)
                            self.parts.append(text)
                            yield {"type": "delta", "text": text}
                    elif event["type"] == "tool_call":
                        if self.masker and event["arguments"] is not None:
                            event = dict(event, arguments=self.masker.unmask_data(event["arguments"]))
                        calls.append(event)
                    elif event["type"] == "usage":
                        round_usage = event
            except ProviderError as error:
                self.status = "error"
                self.error = error
                self._record_round(self._outgoing(messages[traced:]), "".join(round_parts), [], None, round_started)
                return
            finally:
                tail = unmasker.flush() if unmasker else ""
                if tail:
                    round_parts.append(tail)
                    self.parts.append(tail)
                if round_usage:
                    for key in self.usage:
                        self.usage[key] += round_usage.get(key, 0)
            if tail:
                yield {"type": "delta", "text": tail}
            round_text = "".join(round_parts)
            self._record_round(self._outgoing(messages[traced:]), round_text, calls, round_usage, round_started)
            traced = len(messages) + 1
            if not calls or not self.execute:
                self.final_text = round_text
                return
            tool_messages, payloads, waiting = self.execute(step, round_text, calls)
            yield {"type": "tools", "calls": payloads}
            if waiting:
                self.status = "waiting"
                return
            step += 1
            note = self._over_limit(step)
            if note:
                self.parts.append(note)
                self.final_text = note.strip()
                yield {"type": "delta", "text": note}
                return
            messages.append({"role": "assistant", "content": round_text, "tool_calls": [
                {"id": call["id"], "name": call["name"], "arguments": call["arguments"] or {}, "meta": call["meta"]}
                for call in calls
            ]})
            messages.extend(tool_messages)
            if round_text:
                self.parts.append("\n\n")
                yield {"type": "delta", "text": "\n\n"}
