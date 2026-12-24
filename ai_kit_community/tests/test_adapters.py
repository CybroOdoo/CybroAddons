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
from odoo.tests import TransactionCase, tagged

from odoo.addons.ai_kit_community.tools import adapters
from odoo.addons.ai_kit_community.tools.provider_errors import ProviderError
from odoo.addons.ai_kit_community.tools.sse import iter_sse

MESSAGES = [
    {"role": "system", "content": "Be brief."},
    {"role": "user", "content": "Hello"},
    {"role": "assistant", "content": "Hi"},
    {"role": "user", "content": "How are you?"},
]


def run_stream(adapter, chunks):
    state = {}
    events = []
    for name, data in chunks:
        events.extend(adapter.parse_stream_event(name, data, state))
    return events


@tagged("post_install", "-at_install")
class TestAdapters(TransactionCase):

    def test_sse_reader(self):
        lines = [": keep-alive", "event: ping", "data: {\"a\": 1}", "", "data: one", "data: two", "", "data: last"]
        self.assertEqual(
            list(iter_sse(lines)), [("ping", '{"a": 1}'), ("", "one\ntwo"), ("", "last")],
        )

    def test_openai_request(self):
        adapter = adapters.get_adapter(
            adapters.OPENAI_COMPATIBLE, adapters.Endpoint("https://api.example.com/v1/", "sk-1"),
        )
        options = adapters.ChatOptions(max_tokens=500, max_tokens_param="max_completion_tokens")
        request = adapter.chat_request("gpt-x", MESSAGES, options, stream=True)
        self.assertEqual(request.url, "https://api.example.com/v1/chat/completions")
        self.assertEqual(request.headers["Authorization"], "Bearer sk-1")
        self.assertEqual(request.payload["model"], "gpt-x")
        self.assertEqual(request.payload["messages"][0], {"role": "system", "content": "Be brief."})
        self.assertEqual(request.payload["max_completion_tokens"], 500)
        self.assertNotIn("max_tokens", request.payload)
        self.assertNotIn("temperature", request.payload, "Sampling is only sent when configured")
        self.assertEqual(request.payload["stream_options"], {"include_usage": True})

    def test_openai_request_options(self):
        endpoint = adapters.Endpoint("http://localhost:11434/v1", "", extra_headers={"X-Team": "a"})
        adapter = adapters.get_adapter(adapters.OPENAI_COMPATIBLE, endpoint)
        options = adapters.ChatOptions(temperature=0.2, stream_usage=False)
        request = adapter.chat_request("llama", MESSAGES, options, stream=True)
        self.assertNotIn("Authorization", request.headers, "No key, no authentication header")
        self.assertEqual(request.headers["X-Team"], "a")
        self.assertEqual(request.payload["temperature"], 0.2)
        self.assertNotIn("stream_options", request.payload)
        azure = adapters.get_adapter(
            adapters.OPENAI_COMPATIBLE, adapters.Endpoint("https://x/openai/v1", "k", "api_key_header"),
        )
        self.assertEqual(azure.chat_request("d", MESSAGES, adapters.ChatOptions()).headers["api-key"], "k")

    def test_openai_parse(self):
        adapter = adapters.get_adapter(adapters.OPENAI_COMPATIBLE, adapters.Endpoint("https://x"))
        result = adapter.parse_chat({
            "choices": [{"message": {"content": "Fine"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 60}},
        })
        self.assertEqual(result.text, "Fine")
        self.assertEqual((result.input_tokens, result.cached_tokens, result.output_tokens), (40, 60, 7))
        with self.assertRaises(ProviderError) as caught:
            adapter.parse_chat({"choices": []})
        self.assertEqual(caught.exception.kind, "invalid_response")

    def test_openai_stream(self):
        adapter = adapters.get_adapter(adapters.OPENAI_COMPATIBLE, adapters.Endpoint("https://x"))
        events = run_stream(adapter, [
            ("", {"choices": [{"delta": {"role": "assistant", "content": ""}}]}),
            ("", {"choices": [{"delta": {"content": "Fi"}}]}),
            ("", {"choices": [{"delta": {"content": "ne"}, "finish_reason": "stop"}]}),
            ("", {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 2}}),
        ])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "Fine")
        self.assertEqual(
            events[-1], {"type": "usage", "input_tokens": 9, "output_tokens": 2, "cached_tokens": 0},
        )
        self.assertEqual(
            run_stream(adapter, [("", {"error": {"message": "overloaded"}})]),
            [{"type": "error", "detail": "overloaded"}],
        )

    def test_openai_models(self):
        adapter = adapters.get_adapter(adapters.OPENAI_COMPATIBLE, adapters.Endpoint("https://x"))
        self.assertEqual(adapter.models_request().url, "https://x/models")
        models = adapter.parse_models({"data": [
            {"id": "a/b", "name": "A B", "context_length": 8000, "pricing": {"prompt": "0.000002", "completion": "0.00001"}},
            {"id": "plain"},
            {"object": "broken"},
        ]})
        self.assertEqual([m.code for m in models], ["a/b", "plain"])
        self.assertAlmostEqual(models[0].input_price, 2.0)
        self.assertAlmostEqual(models[0].output_price, 10.0)
        self.assertEqual(models[1].name, "plain")

    def test_anthropic_request(self):
        adapter = adapters.get_adapter(
            adapters.ANTHROPIC, adapters.Endpoint("https://api.anthropic.com", "sk-ant", "x_api_key"),
        )
        request = adapter.chat_request("claude-x", MESSAGES, adapters.ChatOptions(temperature=0.3))
        self.assertEqual(request.url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(request.headers["x-api-key"], "sk-ant")
        self.assertEqual(request.headers["anthropic-version"], adapters.ANTHROPIC_API_VERSION)
        self.assertEqual(request.payload["system"], "Be brief.")
        self.assertEqual([m["role"] for m in request.payload["messages"]], ["user", "assistant", "user"])
        self.assertEqual(request.payload["max_tokens"], adapters.ANTHROPIC_DEFAULT_MAX_TOKENS)
        self.assertNotIn("temperature", request.payload, "This API version rejects sampling parameters")
        self.assertNotIn("stream", request.payload)
        streamed = adapter.chat_request("claude-x", MESSAGES, adapters.ChatOptions(max_tokens=900), stream=True)
        self.assertTrue(streamed.payload["stream"])
        self.assertEqual(streamed.payload["max_tokens"], 900)

    def test_anthropic_parse(self):
        adapter = adapters.get_adapter(adapters.ANTHROPIC, adapters.Endpoint("https://x"))
        result = adapter.parse_chat({
            "content": [
                {"type": "thinking", "thinking": ""},
                {"type": "text", "text": "Fine"},
                {"type": "text", "text": "!"},
            ],
            "stop_reason": "end_turn",
            "usage": {
                "input_tokens": 10, "output_tokens": 3,
                "cache_read_input_tokens": 50, "cache_creation_input_tokens": 5,
            },
        })
        self.assertEqual(result.text, "Fine!")
        self.assertEqual((result.input_tokens, result.cached_tokens, result.output_tokens), (15, 50, 3))
        refusal = adapter.parse_chat({"content": [], "stop_reason": "refusal", "usage": {}})
        self.assertEqual((refusal.text, refusal.stop_reason), ("", "refusal"))

    def test_anthropic_stream(self):
        adapter = adapters.get_adapter(adapters.ANTHROPIC, adapters.Endpoint("https://x"))
        events = run_stream(adapter, [
            ("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 12, "output_tokens": 1}}}),
            ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
            ("content_block_delta", {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "x"}}),
            ("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Fi"}}),
            ("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "ne"}}),
            ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 4}}),
            ("message_stop", {"type": "message_stop"}),
        ])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "Fine")
        usage = [e for e in events if e["type"] == "usage"][-1]
        self.assertEqual((usage["input_tokens"], usage["output_tokens"]), (12, 4))
        self.assertIn({"type": "stop", "reason": "end_turn"}, events)
        self.assertEqual(
            run_stream(adapter, [("error", {"type": "error", "error": {"message": "Overloaded"}})]),
            [{"type": "error", "detail": "Overloaded"}],
        )

    def test_anthropic_models(self):
        adapter = adapters.get_adapter(adapters.ANTHROPIC, adapters.Endpoint("https://x"))
        models = adapter.parse_models({"data": [
            {"id": "claude-x", "display_name": "Claude X", "max_input_tokens": 1000000, "max_tokens": 128000},
        ]})
        self.assertEqual(
            (models[0].code, models[0].name, models[0].context_window, models[0].max_output_tokens),
            ("claude-x", "Claude X", 1000000, 128000),
        )

    def test_gemini_request(self):
        adapter = adapters.get_adapter(
            adapters.GEMINI, adapters.Endpoint("https://generativelanguage.googleapis.com", "g-key", "x_goog_api_key"),
        )
        request = adapter.chat_request("models/gemini-x", MESSAGES, adapters.ChatOptions(max_tokens=300, temperature=0.1))
        self.assertEqual(
            request.url, "https://generativelanguage.googleapis.com/v1beta/models/gemini-x:generateContent",
        )
        self.assertEqual(request.headers["x-goog-api-key"], "g-key")
        self.assertEqual(request.payload["systemInstruction"], {"parts": [{"text": "Be brief."}]})
        self.assertEqual([c["role"] for c in request.payload["contents"]], ["user", "model", "user"])
        self.assertEqual(request.payload["generationConfig"], {"maxOutputTokens": 300, "temperature": 0.1})
        streamed = adapter.chat_request("gemini-x", MESSAGES, adapters.ChatOptions(), stream=True)
        self.assertTrue(streamed.url.endswith("/gemini-x:streamGenerateContent?alt=sse"))
        self.assertNotIn("generationConfig", streamed.payload)

    def test_gemini_parse_and_stream(self):
        adapter = adapters.get_adapter(adapters.GEMINI, adapters.Endpoint("https://x"))
        result = adapter.parse_chat({
            "candidates": [{
                "content": {"parts": [{"text": "hidden", "thought": True}, {"text": "Fine"}]},
                "finishReason": "STOP",
            }],
            "usageMetadata": {
                "promptTokenCount": 20, "candidatesTokenCount": 4,
                "cachedContentTokenCount": 5, "thoughtsTokenCount": 6,
            },
        })
        self.assertEqual(result.text, "Fine")
        self.assertEqual((result.input_tokens, result.cached_tokens, result.output_tokens), (15, 5, 10))
        blocked = adapter.parse_chat({"promptFeedback": {"blockReason": "SAFETY"}})
        self.assertEqual((blocked.text, blocked.stop_reason), ("", "SAFETY"))
        events = run_stream(adapter, [
            ("", {"candidates": [{"content": {"parts": [{"text": "Fi"}]}}]}),
            ("", {
                "candidates": [{"content": {"parts": [{"text": "ne"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2},
            }),
        ])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "Fine")
        self.assertEqual(events[-1]["output_tokens"], 2)

    def test_gemini_models(self):
        adapter = adapters.get_adapter(adapters.GEMINI, adapters.Endpoint("https://x"))
        models = adapter.parse_models({"models": [
            {"name": "models/gemini-x", "displayName": "Gemini X", "inputTokenLimit": 1000, "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/embed-x", "supportedGenerationMethods": ["embedContent"]},
        ]})
        self.assertEqual([(m.code, m.chat_capable) for m in models], [("gemini-x", True), ("embed-x", False)])
        self.assertEqual([m.purpose for m in models], ["", "embedding"], "Embedding models are imported for knowledge search")
