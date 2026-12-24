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
"""Wire-format adapters.

An adapter turns the neutral conversation used by AI Kit into the request a
provider expects, and turns the provider's answer back into neutral values.
Adapters are pure: they never open a connection, which keeps them testable
against recorded payload shapes.

Neutral conversation: a list of ``{"role": "system" | "user" | "assistant",
"content": str}`` dictionaries. Two more shapes carry tool use:

- an assistant turn asking for tools adds ``"tool_calls": [{"id": str, "name": str,
  "arguments": dict, "meta": dict}]``
- the outcome of one call is ``{"role": "tool", "tool_call_id": str, "name": str,
  "content": str}``

A user turn may carry files the model should look at or listen to:
``"files": [{"name": str, "mime": str, "data": base64 str}]``.

Neutral tool definition: ``{"name": str, "description": str, "parameters": JSON schema}``.

Neutral stream events:

- ``{"type": "delta", "text": str}``
- ``{"type": "tool_call", "id": str, "name": str, "arguments": dict | None, "meta": dict}``
  (``arguments`` is ``None`` when the provider sent text that is not valid JSON)
- ``{"type": "usage", "input_tokens": int, "output_tokens": int, "cached_tokens": int}``
  (cumulative; ``input_tokens`` never includes ``cached_tokens``)
- ``{"type": "stop", "reason": str}``
- ``{"type": "error", "detail": str}``
"""
import base64
import json
import struct
from datetime import datetime
from dataclasses import dataclass, field

from . import provider_errors
from .provider_errors import ProviderError

OPENAI_COMPATIBLE = "openai_compatible"
ANTHROPIC = "anthropic"
GEMINI = "gemini"

ANTHROPIC_API_VERSION = "2026-10-21"
ANTHROPIC_DEFAULT_MAX_TOKENS = 16000
ANTHROPIC_DEFAULT_STREAM_MAX_TOKENS = 64000


@dataclass
class Endpoint:
    """Connection settings of one provider."""

    base_url: str
    api_key: str = ""
    auth_style: str = "bearer"
    extra_headers: dict = field(default_factory=dict)


@dataclass
class ChatOptions:
    """Per-call settings; ``None`` means "do not send the parameter"."""

    max_tokens: int | None = None
    temperature: float | None = None
    max_tokens_param: str = "max_tokens"
    stream_usage: bool = True


@dataclass
class HttpRequest:
    method: str
    url: str
    headers: dict
    payload: dict | None = None
    # Multipart requests: ``form`` holds the text parts, ``upload`` is ``(field, name, bytes, mime)``.
    form: dict | None = None
    upload: tuple | None = None


@dataclass
class EmbedResult:
    vectors: list = field(default_factory=list)
    input_tokens: int = 0


@dataclass
class MediaResult:
    """Binary output of a model: synthesised speech or a generated image."""

    data: bytes = b""
    mime: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ChatResult:
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    stop_reason: str = ""
    tool_calls: list = field(default_factory=list)


@dataclass
class ModelInfo:
    code: str
    name: str = ""
    context_window: int = 0
    max_output_tokens: int = 0
    input_price: float = 0.0
    output_price: float = 0.0
    chat_capable: bool = True
    purpose: str = ""
    # Release time as seconds since 1970, 0 when the provider does not say.
    created: int = 0


def _as_int(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _as_timestamp(value):
    """Read a release time given as seconds or as an ISO 8601 date."""
    if isinstance(value, str) and not value.strip().isdigit():
        try:
            return max(0, int(datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()))
        except ValueError:
            return 0
    return _as_int(value)


def _as_float(value):
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def _parse_arguments(raw):
    """Return tool arguments as a dictionary, or ``None`` when they cannot be read."""
    if isinstance(raw, dict):
        return raw
    if raw in (None, ""):
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _tool_call(call_id, name, arguments, meta=None):
    return {"type": "tool_call", "id": call_id or "", "name": name or "", "arguments": arguments, "meta": meta or {}}


def _data_url(file):
    return f"data:{file['mime']};base64,{file['data']}"


def pcm_to_wav(pcm, rate=24000, channels=1, sample_width=2):
    """Wrap raw PCM samples in a WAV header so browsers can play them."""
    byte_rate = rate * channels * sample_width
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, byte_rate, channels * sample_width, sample_width * 8,
    ) + b"data" + struct.pack("<I", len(pcm))
    return header + pcm


def _unsupported(what):
    return ProviderError(provider_errors.UNSUPPORTED, f"This kind of provider has no {what} interface.")


def _split_system(messages):
    """Return ``(system_text, other_messages)``."""
    system_parts = [m["content"] for m in messages if m["role"] == "system" and m["content"]]
    others = [m for m in messages if m["role"] != "system"]
    return "\n\n".join(system_parts), others


class Adapter:
    """Base class of the wire-format adapters."""

    kind = None

    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.base_url = (endpoint.base_url or "").rstrip("/")

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        key = self.endpoint.api_key
        style = self.endpoint.auth_style
        if key and style == "bearer":
            headers["Authorization"] = f"Bearer {key}"
        elif key and style == "api_key_header":
            headers["api-key"] = key
        elif key and style == "x_api_key":
            headers["x-api-key"] = key
        elif key and style == "x_goog_api_key":
            headers["x-goog-api-key"] = key
        headers.update(self.endpoint.extra_headers or {})
        return headers

    def chat_request(self, model_code, messages, options, stream=False, tools=None):
        raise NotImplementedError

    def parse_chat(self, body):
        raise NotImplementedError

    def finish_stream(self, state):
        """Return the neutral events still held back when a stream ends."""
        return []

    def parse_stream_event(self, event_name, data, state):
        """Translate one provider stream event into neutral events.

        :param dict state: scratch space owned by the adapter for one stream
        """
        raise NotImplementedError

    def models_request(self):
        raise NotImplementedError

    def parse_models(self, body):
        raise NotImplementedError

    # Interfaces only some providers offer; the default is a clear refusal.

    def embed_request(self, model_code, texts, dimensions=0):
        raise _unsupported("embedding")

    def parse_embeddings(self, body):
        raise _unsupported("embedding")

    def transcribe_request(self, model_code, name, mime, data, language=""):
        raise _unsupported("transcription")

    def parse_transcription(self, body):
        raise _unsupported("transcription")

    def speech_request(self, model_code, text, voice=""):
        raise _unsupported("speech")

    def parse_speech(self, content, content_type):
        raise _unsupported("speech")

    def image_request(self, model_code, prompt, size=""):
        raise _unsupported("image")

    def parse_image(self, body):
        """Return a :class:`MediaResult`, or the URL the image must be downloaded from."""
        raise _unsupported("image")


class OpenAICompatibleAdapter(Adapter):
    """Chat Completions format, spoken by most cloud and local servers."""

    kind = OPENAI_COMPATIBLE

    @staticmethod
    def _message(message):
        if message["role"] == "tool":
            return {"role": "tool", "tool_call_id": message["tool_call_id"], "content": message["content"]}
        row = {"role": message["role"], "content": message["content"]}
        if message.get("files"):
            parts = [{"type": "text", "text": message["content"]}] if message["content"] else []
            for file in message["files"]:
                if file["mime"].startswith("image/"):
                    parts.append({"type": "image_url", "image_url": {"url": _data_url(file)}})
                elif file["mime"].startswith("audio/"):
                    parts.append({"type": "input_audio", "input_audio": {
                        "data": file["data"], "format": "mp3" if "mpeg" in file["mime"] else "wav",
                    }})
                else:
                    parts.append({"type": "file", "file": {"filename": file["name"], "file_data": _data_url(file)}})
            row["content"] = parts
        if message.get("tool_calls"):
            row["content"] = message["content"] or None
            row["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": json.dumps(call["arguments"] or {})},
                }
                for call in message["tool_calls"]
            ]
        return row

    def chat_request(self, model_code, messages, options, stream=False, tools=None):
        payload = {
            "model": model_code,
            "messages": [self._message(m) for m in messages],
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parameters": tool["parameters"],
                    },
                }
                for tool in tools
            ]
        if options.max_tokens:
            payload[options.max_tokens_param or "max_tokens"] = options.max_tokens
        if options.temperature is not None:
            payload["temperature"] = options.temperature
        if stream:
            payload["stream"] = True
            if options.stream_usage:
                payload["stream_options"] = {"include_usage": True}
        return HttpRequest("POST", f"{self.base_url}/chat/completions", self._headers(), payload)

    @staticmethod
    def _usage(usage):
        usage = usage or {}
        prompt = _as_int(usage.get("prompt_tokens"))
        cached = min(prompt, _as_int((usage.get("prompt_tokens_details") or {}).get("cached_tokens")))
        return {
            "input_tokens": prompt - cached,
            "output_tokens": _as_int(usage.get("completion_tokens")),
            "cached_tokens": cached,
        }

    def parse_chat(self, body):
        choices = body.get("choices") if isinstance(body, dict) else None
        if not choices:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no choices.")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        tool_calls = []
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            tool_calls.append(_tool_call(call.get("id"), function.get("name"), _parse_arguments(function.get("arguments"))))
        return ChatResult(
            text=content or "",
            stop_reason=choices[0].get("finish_reason") or "",
            tool_calls=tool_calls,
            **self._usage(body.get("usage")),
        )

    def parse_stream_event(self, event_name, data, state):
        events = []
        if data.get("error"):
            error = data["error"]
            detail = error.get("message") if isinstance(error, dict) else str(error)
            return [{"type": "error", "detail": detail or ""}]
        for choice in data.get("choices") or []:
            text = (choice.get("delta") or {}).get("content")
            if text:
                events.append({"type": "delta", "text": text})
            # A tool call arrives in pieces: its name first, then its arguments as text fragments.
            pending = state.setdefault("tool_calls", {})
            for piece in (choice.get("delta") or {}).get("tool_calls") or []:
                slot = pending.setdefault(piece.get("index", len(pending)), {"id": "", "name": "", "arguments": ""})
                function = piece.get("function") or {}
                slot["id"] = piece.get("id") or slot["id"]
                slot["name"] = function.get("name") or slot["name"]
                fragment = function.get("arguments")
                if isinstance(fragment, dict):
                    slot["arguments"] = json.dumps(fragment)
                elif fragment:
                    slot["arguments"] += fragment
            if choice.get("finish_reason"):
                events.extend(self.finish_stream(state))
                events.append({"type": "stop", "reason": choice["finish_reason"]})
        if data.get("usage"):
            events.append({"type": "usage", **self._usage(data["usage"])})
        return events

    def finish_stream(self, state):
        pending = state.pop("tool_calls", None) or {}
        return [
            _tool_call(slot["id"], slot["name"], _parse_arguments(slot["arguments"]))
            for _index, slot in sorted(pending.items())
            if slot["name"]
        ]

    def models_request(self):
        return HttpRequest("GET", f"{self.base_url}/models", self._headers())

    def parse_models(self, body):
        rows = body.get("data") if isinstance(body, dict) else body
        models = []
        for row in rows or []:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            pricing = row.get("pricing") or {}
            models.append(ModelInfo(
                code=row["id"],
                name=row.get("name") or row["id"],
                context_window=_as_int(row.get("context_length") or row.get("context_window")),
                # Aggregators publish a price per token; AI Kit stores it per million.
                input_price=_as_float(pricing.get("prompt")) * 1_000_000,
                output_price=_as_float(pricing.get("completion")) * 1_000_000,
                created=_as_timestamp(row.get("created")),
            ))
        return models

    def embed_request(self, model_code, texts, dimensions=0):
        payload = {"model": model_code, "input": list(texts)}
        if dimensions:
            payload["dimensions"] = dimensions
        return HttpRequest("POST", f"{self.base_url}/embeddings", self._headers(), payload)

    def parse_embeddings(self, body):
        rows = body.get("data") if isinstance(body, dict) else None
        if not isinstance(rows, list) or not rows:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no embeddings.")
        rows = sorted(rows, key=lambda row: row.get("index", 0))
        return EmbedResult(
            vectors=[row.get("embedding") or [] for row in rows],
            input_tokens=_as_int((body.get("usage") or {}).get("prompt_tokens")),
        )

    def _multipart_headers(self):
        # The transport writes the multipart content type itself, boundary included.
        return {name: value for name, value in self._headers().items() if name.lower() != "content-type"}

    def transcribe_request(self, model_code, name, mime, data, language=""):
        form = {"model": model_code}
        if language:
            form["language"] = language
        return HttpRequest(
            "POST", f"{self.base_url}/audio/transcriptions", self._multipart_headers(),
            form=form, upload=("file", name or "audio", data, mime),
        )

    def parse_transcription(self, body):
        if not isinstance(body, dict) or not isinstance(body.get("text"), str):
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no transcript.")
        usage = body.get("usage") or {}
        return ChatResult(
            text=body["text"].strip(),
            input_tokens=_as_int(usage.get("input_tokens")),
            output_tokens=_as_int(usage.get("output_tokens")),
        )

    def speech_request(self, model_code, text, voice=""):
        payload = {"model": model_code, "input": text, "voice": voice or "alloy", "response_format": "mp3"}
        return HttpRequest("POST", f"{self.base_url}/audio/speech", self._headers(), payload)

    def parse_speech(self, content, content_type):
        if not content:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no audio.")
        mime = (content_type or "").split(";")[0].strip()
        return MediaResult(data=content, mime=mime if mime.startswith("audio/") else "audio/mpeg")

    def image_request(self, model_code, prompt, size=""):
        payload = {"model": model_code, "prompt": prompt, "n": 1}
        if size:
            payload["size"] = size
        return HttpRequest("POST", f"{self.base_url}/images/generations", self._headers(), payload)

    def parse_image(self, body):
        rows = body.get("data") if isinstance(body, dict) else None
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no image.")
        usage = body.get("usage") or {}
        if rows[0].get("b64_json"):
            try:
                data = base64.b64decode(rows[0]["b64_json"])
            except ValueError as error:
                raise ProviderError(provider_errors.INVALID_RESPONSE, "The image could not be decoded.") from error
            return MediaResult(
                data=data, mime="image/png",
                input_tokens=_as_int(usage.get("input_tokens")), output_tokens=_as_int(usage.get("output_tokens")),
            )
        if isinstance(rows[0].get("url"), str):
            return rows[0]["url"]
        raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no image.")


class AnthropicAdapter(Adapter):
    """Anthropic Messages format."""

    kind = ANTHROPIC

    def _headers(self):
        headers = super()._headers()
        headers["anthropic-version"] = ANTHROPIC_API_VERSION
        return headers

    @staticmethod
    def _messages(messages):
        rows = []
        for message in messages:
            if message["role"] == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": message["tool_call_id"],
                    "content": message["content"],
                }
                # The results of one round of calls travel together in a single user turn.
                if rows and rows[-1]["role"] == "user" and isinstance(rows[-1]["content"], list):
                    rows[-1]["content"].append(block)
                else:
                    rows.append({"role": "user", "content": [block]})
            elif message.get("tool_calls"):
                blocks = [{"type": "text", "text": message["content"]}] if message["content"] else []
                blocks.extend(
                    {"type": "tool_use", "id": call["id"], "name": call["name"], "input": call["arguments"] or {}}
                    for call in message["tool_calls"]
                )
                rows.append({"role": "assistant", "content": blocks})
            elif message.get("files"):
                blocks = [
                    {
                        "type": "image" if file["mime"].startswith("image/") else "document",
                        "source": {"type": "base64", "media_type": file["mime"], "data": file["data"]},
                    }
                    for file in message["files"]
                ]
                if message["content"]:
                    blocks.append({"type": "text", "text": message["content"]})
                rows.append({"role": message["role"], "content": blocks})
            else:
                rows.append({"role": message["role"], "content": message["content"]})
        return rows

    def chat_request(self, model_code, messages, options, stream=False, tools=None):
        system_text, others = _split_system(messages)
        default_max = ANTHROPIC_DEFAULT_STREAM_MAX_TOKENS if stream else ANTHROPIC_DEFAULT_MAX_TOKENS
        payload = {
            "model": model_code,
            "max_tokens": options.max_tokens or default_max,
            "messages": self._messages(others),
        }
        if system_text:
            payload["system"] = system_text
        if tools:
            payload["tools"] = [
                {"name": tool["name"], "description": tool["description"], "input_schema": tool["parameters"]}
                for tool in tools
            ]
        # Sampling parameters are rejected on this API version, so
        # ``options.temperature`` is deliberately never forwarded.
        if stream:
            payload["stream"] = True
        return HttpRequest("POST", f"{self.base_url}/v1/messages", self._headers(), payload)

    @staticmethod
    def _usage(usage):
        usage = usage or {}
        return {
            "input_tokens": _as_int(usage.get("input_tokens"))
            + _as_int(usage.get("cache_creation_input_tokens")),
            "output_tokens": _as_int(usage.get("output_tokens")),
            "cached_tokens": _as_int(usage.get("cache_read_input_tokens")),
        }

    def parse_chat(self, body):
        if not isinstance(body, dict) or "content" not in body:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no content.")
        text = "".join(
            block.get("text", "") for block in body.get("content") or []
            if isinstance(block, dict) and block.get("type") == "text"
        )
        tool_calls = [
            _tool_call(block.get("id"), block.get("name"), _parse_arguments(block.get("input")))
            for block in body.get("content") or []
            if isinstance(block, dict) and block.get("type") == "tool_use"
        ]
        return ChatResult(
            text=text, stop_reason=body.get("stop_reason") or "", tool_calls=tool_calls,
            **self._usage(body.get("usage")),
        )

    def parse_stream_event(self, event_name, data, state):
        event_type = data.get("type") or event_name
        usage = state.setdefault("usage", {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0})
        if event_type == "message_start":
            usage.update(self._usage((data.get("message") or {}).get("usage")))
            return [{"type": "usage", **usage}]
        blocks = state.setdefault("blocks", {})
        if event_type == "content_block_start":
            block = data.get("content_block") or {}
            if block.get("type") == "tool_use":
                blocks[data.get("index")] = {"id": block.get("id"), "name": block.get("name"), "arguments": ""}
            return []
        if event_type == "content_block_delta":
            delta = data.get("delta") or {}
            if delta.get("type") == "text_delta" and delta.get("text"):
                return [{"type": "delta", "text": delta["text"]}]
            if delta.get("type") == "input_json_delta" and data.get("index") in blocks:
                blocks[data.get("index")]["arguments"] += delta.get("partial_json") or ""
            return []
        if event_type == "content_block_stop":
            block = blocks.pop(data.get("index"), None)
            if block:
                return [_tool_call(block["id"], block["name"], _parse_arguments(block["arguments"]))]
            return []
        if event_type == "message_delta":
            events = []
            if data.get("usage"):
                usage["output_tokens"] = _as_int(data["usage"].get("output_tokens"))
                events.append({"type": "usage", **usage})
            reason = (data.get("delta") or {}).get("stop_reason")
            if reason:
                events.append({"type": "stop", "reason": reason})
            return events
        if event_type == "error":
            return [{"type": "error", "detail": (data.get("error") or {}).get("message") or ""}]
        return []

    def models_request(self):
        return HttpRequest("GET", f"{self.base_url}/v1/models?limit=1000", self._headers())

    def parse_models(self, body):
        return [
            ModelInfo(
                code=row["id"],
                name=row.get("display_name") or row["id"],
                context_window=_as_int(row.get("max_input_tokens")),
                max_output_tokens=_as_int(row.get("max_tokens")),
                created=_as_timestamp(row.get("created_at")),
            )
            for row in (body.get("data") or [])
            if isinstance(row, dict) and row.get("id")
        ]


class GeminiAdapter(Adapter):
    """Google Gemini ``generateContent`` format."""

    kind = GEMINI

    @staticmethod
    def _contents(messages):
        rows = []
        for message in messages:
            if message["role"] == "tool":
                part = {"functionResponse": {"name": message["name"], "response": {"result": message["content"]}}}
                if rows and rows[-1]["role"] == "user" and "functionResponse" in rows[-1]["parts"][0]:
                    rows[-1]["parts"].append(part)
                else:
                    rows.append({"role": "user", "parts": [part]})
            elif message.get("tool_calls"):
                parts = [{"text": message["content"]}] if message["content"] else []
                for call in message["tool_calls"]:
                    part = {"functionCall": {"name": call["name"], "args": call["arguments"] or {}}}
                    # The model signs its calls; the signature must come back unchanged.
                    signature = (call.get("meta") or {}).get("signature")
                    if signature:
                        part["thoughtSignature"] = signature
                    parts.append(part)
                rows.append({"role": "model", "parts": parts})
            else:
                parts = [
                    {"inlineData": {"mimeType": file["mime"], "data": file["data"]}}
                    for file in message.get("files") or []
                ]
                if message["content"] or not parts:
                    parts.append({"text": message["content"]})
                rows.append({"role": "model" if message["role"] == "assistant" else "user", "parts": parts})
        return rows

    def chat_request(self, model_code, messages, options, stream=False, tools=None):
        system_text, others = _split_system(messages)
        payload = {"contents": self._contents(others)}
        if system_text:
            payload["systemInstruction"] = {"parts": [{"text": system_text}]}
        if tools:
            payload["tools"] = [{
                "functionDeclarations": [
                    {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parametersJsonSchema": tool["parameters"],
                    }
                    for tool in tools
                ],
            }]
        generation = {}
        if options.max_tokens:
            generation["maxOutputTokens"] = options.max_tokens
        if options.temperature is not None:
            generation["temperature"] = options.temperature
        if generation:
            payload["generationConfig"] = generation
        code = model_code.removeprefix("models/")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return HttpRequest(
            "POST", f"{self.base_url}/v1beta/models/{code}:{action}", self._headers(), payload,
        )

    @staticmethod
    def _usage(usage):
        usage = usage or {}
        prompt = _as_int(usage.get("promptTokenCount"))
        cached = min(prompt, _as_int(usage.get("cachedContentTokenCount")))
        return {
            "input_tokens": prompt - cached,
            "output_tokens": _as_int(usage.get("candidatesTokenCount"))
            + _as_int(usage.get("thoughtsTokenCount")),
            "cached_tokens": cached,
        }

    @staticmethod
    def _candidate_text(candidate):
        parts = (candidate.get("content") or {}).get("parts") or []
        return "".join(
            part.get("text", "") for part in parts
            if isinstance(part, dict) and not part.get("thought")
        )

    @staticmethod
    def _candidate_calls(candidate, state):
        calls = []
        for part in (candidate.get("content") or {}).get("parts") or []:
            call = part.get("functionCall") if isinstance(part, dict) else None
            if not call:
                continue
            state["call_count"] = state.get("call_count", 0) + 1
            meta = {"signature": part["thoughtSignature"]} if part.get("thoughtSignature") else {}
            calls.append(_tool_call(
                call.get("id") or f"call_{state['call_count']}", call.get("name"),
                _parse_arguments(call.get("args")), meta,
            ))
        return calls

    def parse_chat(self, body):
        candidates = body.get("candidates") if isinstance(body, dict) else None
        if not candidates:
            block_reason = ((body or {}).get("promptFeedback") or {}).get("blockReason")
            if block_reason:
                return ChatResult(stop_reason=block_reason, **self._usage(body.get("usageMetadata")))
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no candidates.")
        return ChatResult(
            text=self._candidate_text(candidates[0]),
            stop_reason=candidates[0].get("finishReason") or "",
            tool_calls=self._candidate_calls(candidates[0], {}),
            **self._usage(body.get("usageMetadata")),
        )

    def parse_stream_event(self, event_name, data, state):
        if data.get("error"):
            return [{"type": "error", "detail": (data["error"] or {}).get("message") or ""}]
        events = []
        for candidate in data.get("candidates") or []:
            text = self._candidate_text(candidate)
            if text:
                events.append({"type": "delta", "text": text})
            events.extend(self._candidate_calls(candidate, state))
            if candidate.get("finishReason"):
                events.append({"type": "stop", "reason": candidate["finishReason"]})
        if data.get("usageMetadata"):
            events.append({"type": "usage", **self._usage(data["usageMetadata"])})
        return events

    def models_request(self):
        return HttpRequest("GET", f"{self.base_url}/v1beta/models?pageSize=1000", self._headers())

    def parse_models(self, body):
        models = []
        for row in body.get("models") or []:
            if not isinstance(row, dict) or not row.get("name"):
                continue
            methods = row.get("supportedGenerationMethods")
            models.append(ModelInfo(
                code=row["name"].removeprefix("models/"),
                name=row.get("displayName") or row["name"],
                context_window=_as_int(row.get("inputTokenLimit")),
                max_output_tokens=_as_int(row.get("outputTokenLimit")),
                chat_capable=methods is None or "generateContent" in methods,
                purpose="embedding" if methods and "generateContent" not in methods and "embedContent" in methods else "",
            ))
        return models

    def _model_url(self, model_code, action):
        return f"{self.base_url}/v1beta/models/{model_code.removeprefix('models/')}:{action}"

    def embed_request(self, model_code, texts, dimensions=0):
        code = model_code.removeprefix("models/")
        requests = []
        for text in texts:
            row = {"model": f"models/{code}", "content": {"parts": [{"text": text}]}}
            if dimensions:
                row["outputDimensionality"] = dimensions
            requests.append(row)
        return HttpRequest("POST", self._model_url(code, "batchEmbedContents"), self._headers(), {"requests": requests})

    def parse_embeddings(self, body):
        rows = body.get("embeddings") if isinstance(body, dict) else None
        if not isinstance(rows, list) or not rows:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no embeddings.")
        return EmbedResult(vectors=[row.get("values") or [] for row in rows])

    def transcribe_request(self, model_code, name, mime, data, language=""):
        instruction = "Write down exactly what is said in this recording. Return only the transcript."
        if language:
            instruction += f" The recording is in {language}."
        message = {"role": "user", "content": instruction, "files": [{
            "name": name, "mime": mime, "data": base64.b64encode(data).decode(),
        }]}
        return self.chat_request(model_code, [message], ChatOptions())

    def parse_transcription(self, body):
        return self.parse_chat(body)

    def _media_request(self, model_code, text, generation):
        payload = {"contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": generation}
        return HttpRequest("POST", self._model_url(model_code, "generateContent"), self._headers(), payload)

    def _inline_data(self, body, prefix):
        for candidate in (body.get("candidates") if isinstance(body, dict) else None) or []:
            for part in (candidate.get("content") or {}).get("parts") or []:
                inline = part.get("inlineData") if isinstance(part, dict) else None
                if inline and str(inline.get("mimeType", "")).startswith(prefix):
                    try:
                        return base64.b64decode(inline.get("data") or ""), inline["mimeType"]
                    except ValueError as error:
                        raise ProviderError(provider_errors.INVALID_RESPONSE, "The file could not be decoded.") from error
        raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no file.")

    def speech_request(self, model_code, text, voice=""):
        generation = {"responseModalities": ["AUDIO"]}
        if voice:
            generation["speechConfig"] = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
        return self._media_request(model_code, text, generation)

    def parse_speech(self, content, content_type):
        try:
            body = json.loads(content)
        except ValueError as error:
            raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer has no audio.") from error
        data, mime = self._inline_data(body, "audio/")
        usage = self._usage(body.get("usageMetadata"))
        if "L16" in mime or "pcm" in mime:
            # Raw samples: the sampling rate is given as a parameter of the content type.
            rate = next(
                (_as_int(item.split("=")[1]) for item in mime.split(";") if item.strip().startswith("rate=")), 0,
            ) or 24000
            data, mime = pcm_to_wav(data, rate), "audio/wav"
        return MediaResult(data=data, mime=mime, input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"])

    def image_request(self, model_code, prompt, size=""):
        return self._media_request(model_code, prompt, {"responseModalities": ["TEXT", "IMAGE"]})

    def parse_image(self, body):
        data, mime = self._inline_data(body, "image/")
        usage = self._usage(body.get("usageMetadata") if isinstance(body, dict) else None)
        return MediaResult(data=data, mime=mime, input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"])


ADAPTERS = {
    adapter.kind: adapter
    for adapter in (OpenAICompatibleAdapter, AnthropicAdapter, GeminiAdapter)
}


def get_adapter(kind, endpoint):
    return ADAPTERS[kind](endpoint)
