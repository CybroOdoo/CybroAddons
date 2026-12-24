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
"""Runs a chat call described by a :class:`CallSpec`.

Nothing here touches the database, so a call can outlive the request
transaction that prepared it (which is what streaming needs).
"""
import json
import time
from dataclasses import dataclass, field

from . import http_client
from .adapters import ChatOptions, ChatResult, Endpoint, get_adapter
from .provider_errors import ProviderError

MOCK = "mock"
MAX_RETRY_DELAY = 10.0
MOCK_DEFAULT_REPLY = "This is a mock answer from AI Kit."


@dataclass
class CallSpec:
    """Everything needed to call one model, as plain values."""

    kind: str
    model_code: str
    endpoint: Endpoint = field(default_factory=lambda: Endpoint(base_url=""))
    options: ChatOptions = field(default_factory=ChatOptions)
    timeout: int = 60
    max_retries: int = 2
    supports_stream: bool = True
    mock_reply: str = ""
    model_id: int = 0


def estimate_tokens(text):
    """Rough token count used when a provider reports no usage."""
    return (len(text or "") + 3) // 4


def _retry_delay(error, attempt):
    if error.retry_after is not None:
        return min(error.retry_after, MAX_RETRY_DELAY)
    return min(0.5 * (3 ** attempt), MAX_RETRY_DELAY)


def _mock_script(spec):
    """Return the scripted steps of a mock provider, or ``None`` for a plain reply.

    A script is a JSON list. Each step is either a text, or
    ``{"text": str, "tool_calls": [{"name": str, "arguments": dict}]}``. The step
    played is the number of answers already given since the last user message.
    """
    reply = (spec.mock_reply or "").lstrip()
    if not reply.startswith("["):
        return None
    try:
        script = json.loads(reply)
    except ValueError:
        return None
    return script if isinstance(script, list) and script else None


def _mock_result(spec, messages, tools=None):
    last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    script = _mock_script(spec)
    text = spec.mock_reply
    tool_calls = []
    if script:
        step_index = 0
        for message in reversed(messages):
            if message["role"] == "user":
                break
            step_index += message["role"] == "assistant"
        step = script[min(step_index, len(script) - 1)]
        if step_index >= len(script) and not isinstance(step, str):
            step = MOCK_DEFAULT_REPLY
        if isinstance(step, str):
            text = step
        else:
            text = step.get("text") or ""
            if tools:
                tool_calls = [
                    {
                        "type": "tool_call",
                        "id": f"mock_{step_index}_{index}",
                        "name": call.get("name") or "",
                        "arguments": call.get("arguments") if "arguments" in call else {},
                        "meta": {},
                    }
                    for index, call in enumerate(step.get("tool_calls") or [])
                ]
    elif not text:
        text = f"{MOCK_DEFAULT_REPLY}\n\nYou said: {last_user}" if last_user else MOCK_DEFAULT_REPLY
    return ChatResult(
        text=text,
        input_tokens=sum(estimate_tokens(m["content"]) for m in messages),
        output_tokens=estimate_tokens(text),
        stop_reason="tool_calls" if tool_calls else "stop",
        tool_calls=tool_calls,
    )


def complete(spec, messages, sleep=time.sleep, tools=None):
    """Run a non-streaming chat call, retrying transient failures.

    :raises ProviderError: when the call cannot be completed
    """
    if spec.kind == MOCK:
        return _mock_result(spec, messages, tools)
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.chat_request(spec.model_code, messages, spec.options, stream=False, tools=tools)
    attempt = 0
    while True:
        try:
            body = http_client.request_json(
                request.method, request.url, request.headers, request.payload, spec.timeout,
            )
            return adapter.parse_chat(body)
        except ProviderError as error:
            if not error.retryable or attempt >= spec.max_retries:
                raise
            sleep(_retry_delay(error, attempt))
            attempt += 1


def stream(spec, messages, sleep=time.sleep, tools=None):
    """Yield neutral stream events for a chat call.

    Transient failures are retried only while nothing has been yielded, so a
    caller never receives the beginning of an answer twice.

    :raises ProviderError: when the call fails
    """
    if spec.kind == MOCK:
        result = _mock_result(spec, messages, tools)
        words = result.text.split(" ") if result.text else []
        for index, word in enumerate(words):
            yield {"type": "delta", "text": word if index == len(words) - 1 else f"{word} "}
        yield from result.tool_calls
        yield {
            "type": "usage",
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cached_tokens": 0,
        }
        yield {"type": "stop", "reason": "stop"}
        return
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.chat_request(spec.model_code, messages, spec.options, stream=True, tools=tools)
    attempt = 0
    while True:
        started = False
        state = {}
        try:
            for event_name, data in http_client.stream_events(
                request.url, request.headers, request.payload, spec.timeout,
            ):
                for event in adapter.parse_stream_event(event_name, data, state):
                    if event["type"] == "error":
                        raise ProviderError("server", event.get("detail") or "")
                    started = True
                    yield event
            yield from adapter.finish_stream(state)
            return
        except ProviderError as error:
            if started or not error.retryable or attempt >= spec.max_retries:
                raise
            sleep(_retry_delay(error, attempt))
            attempt += 1


def list_models(kind, endpoint, timeout=30):
    """Return the :class:`ModelInfo` list a provider advertises."""
    adapter = get_adapter(kind, endpoint)
    request = adapter.models_request()
    body = http_client.request_json(request.method, request.url, request.headers, None, timeout)
    return adapter.parse_models(body)
