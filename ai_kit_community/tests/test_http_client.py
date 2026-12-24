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
from unittest.mock import patch

import requests

from odoo.tests import TransactionCase, tagged

from odoo.addons.ai_kit_community.tools import adapters, chat_runner, http_client
from odoo.addons.ai_kit_community.tools.provider_errors import ProviderError

from .common import HTTP_REQUEST, FakeResponse

MESSAGES = [{"role": "user", "content": "Hello"}]
OK_BODY = {
    "choices": [{"message": {"content": "Fine"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 3, "completion_tokens": 1},
}


def make_spec(**kwargs):
    values = {
        "kind": adapters.OPENAI_COMPATIBLE,
        "model_code": "m",
        "endpoint": adapters.Endpoint("https://api.example.com/v1", "sk"),
    }
    values.update(kwargs)
    return chat_runner.CallSpec(**values)


@tagged("post_install", "-at_install")
class TestHttpClient(TransactionCase):

    def _error_for(self, response=None, side_effect=None):
        with patch(HTTP_REQUEST, return_value=response, side_effect=side_effect), \
                self.assertRaises(ProviderError) as caught:
            http_client.request_json("POST", "https://api.example.com", {}, {})
        return caught.exception

    def test_status_mapping(self):
        cases = {401: "auth", 403: "auth", 404: "not_found", 429: "rate_limit", 400: "bad_request",
                 408: "timeout", 500: "server", 503: "server", 504: "timeout"}
        for status, kind in cases.items():
            with self.subTest(status=status):
                error = self._error_for(FakeResponse(status, {"error": {"message": "nope"}}))
                self.assertEqual((error.kind, error.status, error.detail), (kind, status, "nope"))

    def test_error_bodies(self):
        self.assertEqual(self._error_for(FakeResponse(500, text="<html>Bad gateway</html>")).detail, "<html>Bad gateway</html>")
        self.assertEqual(self._error_for(FakeResponse(400, {"error": "plain text"})).detail, "plain text")
        self.assertEqual(self._error_for(FakeResponse(400, [{"error": {"message": "listed"}}])).detail, "listed")
        self.assertEqual(self._error_for(FakeResponse(429, {}, headers={"retry-after": "7"})).retry_after, 7.0)
        self.assertEqual(self._error_for(FakeResponse(200, text="not json")).kind, "invalid_response")

    def test_network_failures(self):
        self.assertEqual(self._error_for(side_effect=requests.exceptions.ReadTimeout("slow")).kind, "timeout")
        self.assertEqual(self._error_for(side_effect=requests.exceptions.ConnectionError("down")).kind, "connection")

    def test_error_response_is_closed(self):
        response = FakeResponse(500, {"error": {"message": "x"}})
        self._error_for(response)
        self.assertTrue(response.closed)

    def test_retry_then_success(self):
        delays = []
        responses = [
            FakeResponse(429, {"error": {"message": "slow down"}}, headers={"retry-after": "3"}),
            FakeResponse(503, {"error": {"message": "busy"}}),
            FakeResponse(200, OK_BODY),
        ]
        with patch(HTTP_REQUEST, side_effect=responses) as request:
            result = chat_runner.complete(make_spec(max_retries=2), MESSAGES, sleep=delays.append)
        self.assertEqual(result.text, "Fine")
        self.assertEqual(request.call_count, 3)
        self.assertEqual(delays, [3.0, 1.5], "First delay follows Retry-After, then backs off")

    def test_retry_gives_up(self):
        with patch(HTTP_REQUEST, side_effect=lambda *a, **k: FakeResponse(500, {})) as request, \
                self.assertRaises(ProviderError):
            chat_runner.complete(make_spec(max_retries=1), MESSAGES, sleep=lambda delay: None)
        self.assertEqual(request.call_count, 2)

    def test_no_retry_on_client_error(self):
        with patch(HTTP_REQUEST, return_value=FakeResponse(401, {})) as request, \
                self.assertRaises(ProviderError) as caught:
            chat_runner.complete(make_spec(max_retries=3), MESSAGES, sleep=lambda delay: None)
        self.assertEqual(request.call_count, 1)
        self.assertFalse(caught.exception.retryable)

    def test_stream(self):
        lines = [
            'data: {"choices": [{"delta": {"content": "Fi"}}]}', "",
            "data: not-json", "",
            'data: {"choices": [{"delta": {"content": "ne"}}]}', "",
            'data: {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}', "",
            "data: [DONE]", "",
            'data: {"choices": [{"delta": {"content": "ignored"}}]}', "",
        ]
        response = FakeResponse(200, lines=lines)
        with patch(HTTP_REQUEST, return_value=response) as request:
            events = list(chat_runner.stream(make_spec(), MESSAGES))
        self.assertTrue(request.call_args.kwargs["stream"])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "Fine")
        self.assertEqual(events[-1]["type"], "usage")
        self.assertTrue(response.closed)

    def test_stream_retries_only_before_first_event(self):
        good = FakeResponse(200, lines=['data: {"choices": [{"delta": {"content": "ok"}}]}', ""])
        with patch(HTTP_REQUEST, side_effect=[FakeResponse(503, {}), good]) as request:
            events = list(chat_runner.stream(make_spec(max_retries=1), MESSAGES, sleep=lambda delay: None))
        self.assertEqual(request.call_count, 2)
        self.assertEqual(events, [{"type": "delta", "text": "ok"}])

        broken = FakeResponse(200, lines=[
            'data: {"choices": [{"delta": {"content": "par"}}]}', "",
            'data: {"error": {"message": "overloaded"}}', "",
        ])
        received = []
        with patch(HTTP_REQUEST, side_effect=[broken, good]) as request, self.assertRaises(ProviderError):
            for event in chat_runner.stream(make_spec(max_retries=1), MESSAGES, sleep=lambda delay: None):
                received.append(event)
        self.assertEqual(request.call_count, 1, "A started answer is never requested again")
        self.assertEqual(received, [{"type": "delta", "text": "par"}])

    def test_mock_needs_no_network(self):
        spec = chat_runner.CallSpec(kind=chat_runner.MOCK, model_code="mock", mock_reply="Hello there friend")
        with patch(HTTP_REQUEST, side_effect=AssertionError("network used")):
            self.assertEqual(chat_runner.complete(spec, MESSAGES).text, "Hello there friend")
            events = list(chat_runner.stream(spec, MESSAGES))
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "Hello there friend")
        self.assertEqual(len([e for e in events if e["type"] == "delta"]), 3)
