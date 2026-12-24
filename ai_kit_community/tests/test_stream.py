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
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import HTTP_REQUEST, AiKitCommon, FakeResponse

STREAM_URL = "/ai_kit_community/chat/stream"


@tagged("post_install", "-at_install")
class TestStream(AiKitCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_ai.password = "ai_user_password"
        cls.provider.mock_reply = "Streaming works fine"

    def post(self, payload, authenticate=True):
        if authenticate:
            self.authenticate("ai_user", "ai_user_password")
        response = self.url_open(STREAM_URL, data={
            "csrf_token": self.csrf_token(),
            "payload": json.dumps(payload),
        })
        events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
        return response, events

    def test_stream_turn(self):
        response, events = self.post({"text": "Hello there"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("application/x-ndjson"))
        self.assertEqual(response.headers["X-Accel-Buffering"], "no")
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[0]["title"], "Hello there")
        deltas = [event["text"] for event in events if event["type"] == "delta"]
        self.assertEqual(len(deltas), 3, "The answer arrives in several pieces")
        self.assertEqual("".join(deltas), "Streaming works fine")
        done = events[-1]
        self.assertEqual(done["type"], "done")
        self.assertEqual((done["message"]["content"], done["message"]["state"]), ("Streaming works fine", "done"))

        conversation = self.env["ai.kit.conversation"].browse(events[0]["conversation_id"])
        self.assertEqual(conversation.user_id, self.user_ai)
        self.assertEqual(conversation.message_ids.mapped("role"), ["user", "assistant"])
        answer = conversation.message_ids[-1]
        self.assertEqual((answer.content, answer.state), ("Streaming works fine", "done"))
        self.assertEqual(answer.usage_id.status, "ok")
        self.assertEqual(answer.usage_id.conversation_id, conversation)
        self.assertEqual(answer.usage_id.user_id, self.user_ai)

        _response, events = self.post({"conversation_id": conversation.id, "text": "Again"})
        self.assertEqual(events[0]["conversation_id"], conversation.id)
        self.assertEqual(len(conversation.message_ids), 4)

    def test_stream_with_tools_waits_then_resumes(self):
        self.user_ai.group_ids += self.env.ref("base.group_partner_manager")
        self.provider.mock_reply = json.dumps([
            {"text": "Let me check.", "tool_calls": [{"name": "search_records", "arguments": {
                "model": "res.partner", "domain": [["id", "=", self.partner.id]],
            }}]},
            {"text": "I will rename it.", "tool_calls": [{"name": "update_record", "arguments": {
                "model": "res.partner", "ids": [self.partner.id], "values": {"name": "Renamed By AI"},
            }}]},
            "It is renamed.",
        ])
        _response, events = self.post({"text": "Rename the contact"})
        kinds = [event["type"] for event in events]
        self.assertEqual(kinds.count("tools"), 2)
        lookup, change = [event["calls"][0] for event in events if event["type"] == "tools"]
        self.assertEqual((lookup["risk"], lookup["state"]), ("read", "done"))
        self.assertEqual((change["risk"], change["state"]), ("write", "pending"))
        self.assertEqual(change["preview"]["rows"][0]["after"], "Renamed By AI")
        done = events[-1]["message"]
        self.assertEqual(done["state"], "waiting")
        self.assertEqual(done["content"], "Let me check.\n\nI will rename it.")
        self.assertEqual(len(done["tool_calls"]), 2)
        self.assertEqual(self.partner.name, "Context Partner", "The stream committed nothing but bookkeeping")

        conversation_id = events[0]["conversation_id"]
        _response, refused = self.post({"conversation_id": conversation_id, "resume": True}, authenticate=False)
        self.assertEqual(refused[0]["type"], "error", "Resuming needs every action to be decided")
        self.env["ai.kit.tool.call"].browse(change["id"]).with_user(self.user_ai).action_approve()
        self.assertEqual(self.partner.name, "Renamed By AI")
        _response, events = self.post({"conversation_id": conversation_id, "resume": True}, authenticate=False)
        self.assertEqual(events[0]["assistant_message_id"], done["id"], "The same answer continues")
        done = events[-1]["message"]
        self.assertEqual(done["state"], "done")
        self.assertEqual(done["content"], "Let me check.\n\nI will rename it.\n\nIt is renamed.")
        self.assertEqual(done["tool_calls"][1]["state"], "done")
        message = self.env["ai.kit.message"].browse(done["id"])
        self.assertEqual(len(message.usage_ids), 2, "One usage row per part of the answer")
        self.assertEqual(message.final_content, "It is renamed.")

    def test_stream_with_record_context(self):
        _response, events = self.post({
            "text": "About this contact",
            "context": {"res_model": "res.partner", "res_id": self.partner.id},
        })
        conversation = self.env["ai.kit.conversation"].browse(events[0]["conversation_id"])
        question = conversation.message_ids[0]
        self.assertEqual((question.res_model, question.res_id), ("res.partner", self.partner.id))
        self.assertEqual(conversation.message_ids[-1].usage_id.res_id, self.partner.id)

    def test_stream_regenerate(self):
        _response, events = self.post({"text": "Question"})
        conversation = self.env["ai.kit.conversation"].browse(events[0]["conversation_id"])
        first_answer_id = events[0]["assistant_message_id"]
        _response, events = self.post({"conversation_id": conversation.id, "regenerate": True})
        self.assertEqual(events[-1]["type"], "done")
        self.assertNotEqual(events[0]["assistant_message_id"], first_answer_id)
        self.assertEqual(conversation.message_ids.mapped("role"), ["user", "assistant"])

    def test_refused_turn_leaves_nothing(self):
        self.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", True)
        before = self.env["ai.kit.conversation"].search_count([])
        _response, events = self.post({"text": "Hello"})
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("turned off", events[0]["message"])
        self.assertEqual(self.env["ai.kit.conversation"].search_count([]), before)

    def test_budget_blocks_stream(self):
        self.env["ai.kit.budget"].create({"name": "Tiny", "amount": 0.01})
        self.env["ai.kit.usage"].create({
            "user_id": self.user_ai.id, "company_id": self.company.id, "feature": "chat",
            "status": "ok", "cost": 1.0, "currency_id": self.usd.id,
        })
        _response, events = self.post({"text": "Hello"})
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("Tiny", events[0]["message"])

    def test_other_users_conversation_is_refused(self):
        other = self.env["ai.kit.conversation"].with_user(self.user_other).create({})
        _response, events = self.post({"conversation_id": other.id, "text": "Let me in"})
        self.assertEqual(events[0]["type"], "error")
        self.assertFalse(other.message_ids)

    def test_invalid_payload(self):
        self.authenticate("ai_user", "ai_user_password")
        response = self.url_open(STREAM_URL, data={"csrf_token": self.csrf_token(), "payload": "[1, 2"})
        self.assertEqual(response.status_code, 400)

    def test_requires_login_and_csrf(self):
        response = self.url_open(STREAM_URL, data={"payload": "{}"}, allow_redirects=False)
        self.assertNotEqual(response.status_code, 200)
        self.authenticate("ai_user", "ai_user_password")
        with mute_logger("odoo.http"):
            response = self.url_open(STREAM_URL, data={"payload": json.dumps({"text": "no token"})})
        self.assertEqual(response.status_code, 400)

    @mute_logger("odoo.addons.ai_kit_community.controllers.chat")
    def test_provider_failure_mid_stream(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        broken = FakeResponse(200, lines=[
            'data: {"choices": [{"delta": {"content": "Partial "}}]}', "",
            'data: {"error": {"message": "overloaded"}}', "",
        ])
        with patch(HTTP_REQUEST, return_value=broken):
            _response, events = self.post({"text": "Hello"})
        done = events[-1]
        self.assertEqual(done["type"], "done")
        self.assertEqual((done["message"]["state"], done["message"]["content"]), ("error", "Partial "))
        self.assertTrue(done["message"]["error"])
        usage = self.env["ai.kit.message"].browse(done["message"]["id"]).usage_id
        self.assertEqual((usage.status, usage.error_kind), ("error", "server"))

    @mute_logger("odoo.addons.ai_kit_community.controllers.chat")
    def test_fallback_before_first_token(self):
        self.cloud_model.fallback_model_id = self.model
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch(HTTP_REQUEST, return_value=FakeResponse(401, {"error": {"message": "bad key"}})):
            _response, events = self.post({"text": "Hello"})
        done = events[-1]
        self.assertEqual((done["type"], done["message"]["content"]), ("done", "Streaming works fine"))
        rows = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)], order="id")
        self.assertEqual(rows.mapped("status"), ["error", "ok"])
        self.assertEqual(rows.mapped("model_id"), self.cloud_model | self.model)

    def test_model_without_streaming(self):
        self.model.supports_stream = False
        _response, events = self.post({"text": "Hello"})
        deltas = [event["text"] for event in events if event["type"] == "delta"]
        self.assertEqual(deltas, ["Streaming works fine"], "The whole answer arrives as a single piece")
        self.assertEqual(events[-1]["message"]["state"], "done")

    def test_session_flag(self):
        self.authenticate("ai_user", "ai_user_password")
        info = self.make_jsonrpc_request("/web/session/get_session_info")
        self.assertTrue(info["ai_kit_community_enabled"])
