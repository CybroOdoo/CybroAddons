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

from odoo.tests import BaseCase, tagged

from odoo.addons.ai_kit_community.tools import agent_loop, chat_runner
from odoo.addons.ai_kit_community.tools.masking import Masker, StreamUnmasker

from .common import HTTP_REQUEST, AiKitCommon, FakeResponse

TEXT = (
    "Write to jane.doe@example.com or call +32 475 12 34 56. IBAN BE68 5390 0754 7034, "
    "card 4111 1111 1111 1111, badge EMP-12345. Invoice of 2026-11-30 for 1250.00, order 1234567890123."
)


class TestMasking(BaseCase):

    def test_round_trip(self):
        masker = Masker(extra_patterns=[r"EMP-\d{5}", "(unclosed"])
        masked = masker.mask(TEXT)
        for secret in ("jane.doe@example.com", "475 12 34 56", "BE68 5390 0754 7034", "4111 1111 1111 1111", "EMP-12345"):
            self.assertNotIn(secret, masked)
        for kept in ("2026-11-30", "1250.00", "1234567890123"):
            self.assertIn(kept, masked, "Dates, amounts and order numbers are not personal data")
        self.assertEqual(masker.unmask(masked), TEXT)
        self.assertEqual(masker.mask(masked), masked, "Masking twice changes nothing")

    def test_placeholders_are_stable_across_turns(self):
        first = Masker()
        masked = first.mask("a@example.com and b@example.com, again a@example.com")
        self.assertEqual(masked, "[EMAIL_1] and [EMAIL_2], again [EMAIL_1]")
        second = Masker(first.mapping)
        self.assertEqual(second.mask("b@example.com then c@example.com"), "[EMAIL_2] then [EMAIL_3]")

    def test_nested_data(self):
        masker = Masker()
        masked = masker.mask_data({"values": {"email": "a@example.com", "ids": [1, "b@example.com"]}})
        self.assertEqual(masked, {"values": {"email": "[EMAIL_1]", "ids": [1, "[EMAIL_2]"]}})
        self.assertEqual(masker.unmask_data(masked)["values"]["email"], "a@example.com")

    def test_stream_unmasker_handles_split_placeholders(self):
        masker = Masker()
        masker.mask("a@example.com")
        unmasker = StreamUnmasker(masker)
        pieces = ["Send it to [EM", "AIL_", "1] today, see [1] and [note", "]."]
        text = "".join(unmasker.feed(piece) for piece in pieces) + unmasker.flush()
        self.assertEqual(text, "Send it to a@example.com today, see [1] and [note].")

    def test_loop_masks_outgoing_and_unmasks_tool_arguments(self):
        script = json.dumps([
            {"text": "Writing to [EMAIL_1].", "tool_calls": [{"name": "t", "arguments": {"to": "[EMAIL_1]"}}]},
            "Sent to [EMAIL_1].",
        ])
        spec = chat_runner.CallSpec(kind=chat_runner.MOCK, model_code="m", mock_reply=script)
        seen = {}

        def execute(_round, _text, calls):
            seen["arguments"] = calls[0]["arguments"]
            return [{"role": "tool", "tool_call_id": calls[0]["id"], "name": "t", "content": "ok for a@example.com"}], [], False

        sent = []
        original = chat_runner.stream

        def spy(spec, messages, **kwargs):
            sent.append(json.dumps(messages))
            return original(spec, messages, **kwargs)

        run = agent_loop.AgentRun(
            [spec], [{"role": "user", "content": "Mail a@example.com"}],
            tools=[{"name": "t", "description": "", "parameters": {}}], execute=execute, masker=Masker(),
        )
        with patch.object(chat_runner, "stream", spy):
            list(run.events())
        self.assertEqual(seen["arguments"], {"to": "a@example.com"})
        self.assertEqual(run.text, "Writing to a@example.com.\n\nSent to a@example.com.")
        self.assertTrue(all("a@example.com" not in payload for payload in sent))
        self.assertIn("[EMAIL_1]", sent[1])


@tagged("post_install", "-at_install")
class TestPrivacy(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.ai_kit_chat_model_id = cls.cloud_model
        cls.partner.phone = "+32 475 12 34 56"

    def answer(self, text):
        return FakeResponse(200, {"choices": [{"message": {"content": text}}], "usage": {}})

    def chat(self, text, bodies, **kwargs):
        conversation = self.env["ai.kit.conversation"].with_user(self.user_admin).create({})
        with patch(HTTP_REQUEST, side_effect=bodies) as request:
            conversation.send_message(text, **kwargs)
        return conversation, [json.dumps(call.kwargs["json"]) for call in request.call_args_list]

    def test_masked_values_never_leave(self):
        """Acceptance: masked values are absent from every outgoing payload."""
        self.company.ai_kit_mask_pii = True
        tool_call = FakeResponse(200, {"choices": [{"message": {"content": "", "tool_calls": [{
            "id": "c1", "function": {"name": "search_records", "arguments": json.dumps({
                "model": "res.partner", "domain": [["email", "=", "[EMAIL_1]"]], "fields": ["email", "phone"],
            })},
        }]}}], "usage": {}})
        conversation, payloads = self.chat(
            "Who is context@example.com? My own address is me@example.org.",
            [tool_call, self.answer("It is Context Partner ([EMAIL_1], [PHONE_1]).")],
            context={"res_model": "res.partner", "res_id": self.partner.id},
        )
        self.assertEqual(len(payloads), 2)
        for payload in payloads:
            for secret in ("context@example.com", "me@example.org", "475 12 34 56"):
                self.assertNotIn(secret, payload)
        self.assertIn("[EMAIL_1]", payloads[0])
        answer = conversation.message_ids[-1]
        self.assertEqual(answer.content, "It is Context Partner (context@example.com, +32 475 12 34 56).")
        self.assertEqual(answer.tool_call_ids.res_ids, [self.partner.id], "The tool searched with the real address")
        self.assertEqual(conversation.mask_map["[EMAIL_1]"], "context@example.com")
        _conversation, payloads = self.chat("And again context@example.com", [self.answer("ok")])
        self.assertNotIn("context@example.com", payloads[0])

    def test_masking_covers_one_shot_features(self):
        self.company.ai_kit_mask_pii = True
        engine = self.env["ai.kit.engine"].with_user(self.user_admin)
        with patch(HTTP_REQUEST, return_value=self.answer("Dear [EMAIL_1],")) as request:
            result = engine.generate_text("rewrite", text="hello bob@example.com")
        self.assertNotIn("bob@example.com", json.dumps(request.call_args.kwargs["json"]))
        self.assertEqual(result["text"], "Dear bob@example.com,")

    def test_masking_off_and_local_exemption(self):
        _conversation, payloads = self.chat("Mail context@example.com", [self.answer("ok")])
        self.assertIn("context@example.com", payloads[0])
        self.company.ai_kit_mask_pii = True
        engine = self.env["ai.kit.engine"]
        self.cloud_provider.is_local = True
        self.assertFalse(engine._mask_settings(self.cloud_model)["enabled"])
        self.company.ai_kit_mask_skip_local = False
        self.assertTrue(engine._mask_settings(self.cloud_model)["enabled"])

    def rule(self, model, field_names=(), mode="never"):
        Fields = self.env["ir.model.fields"]
        return self.env["ai.kit.data.rule"].create({
            "model_id": self.env["ir.model"]._get_id(model),
            "field_ids": [(6, 0, [Fields._get(model, name).id for name in field_names])],
            "mode": mode,
        })

    def test_never_send_fields_are_absent_everywhere(self):
        self.rule("res.partner", ["email", "phone"])
        tool_call = FakeResponse(200, {"choices": [{"message": {"content": "", "tool_calls": [
            {"id": "c1", "function": {"name": "read_record", "arguments": json.dumps({"model": "res.partner", "id": self.partner.id})}},
            {"id": "c2", "function": {"name": "search_records", "arguments": json.dumps({"model": "res.partner", "fields": ["email"]})}},
            {"id": "c3", "function": {"name": "search_records", "arguments": json.dumps({"model": "res.partner", "domain": [["email", "ilike", "context"]]})}},
            {"id": "c4", "function": {"name": "describe_model", "arguments": json.dumps({"model": "res.partner"})}},
        ]}}], "usage": {}})
        conversation, payloads = self.chat(
            "Tell me about this contact", [tool_call, self.answer("ok")],
            context={"res_model": "res.partner", "res_id": self.partner.id},
        )
        for payload in payloads:
            self.assertNotIn("context@example.com", payload)
            self.assertNotIn("475 12 34 56", payload)
        self.assertIn("Context Partner", payloads[0], "Other fields still travel")
        calls = conversation.message_ids[-1].tool_call_ids.sorted("sequence")
        self.assertEqual(calls.mapped("state"), ["done", "failed", "failed", "done"])
        described = [row["name"] for row in json.loads(calls[3].result)["fields"]]
        self.assertNotIn("email", described)
        self.assertIn("name", described)

    def test_never_send_model(self):
        self.rule("res.partner")
        engine = self.env["ai.kit.engine"].with_user(self.user_admin)
        self.assertEqual(engine._build_record_context("res.partner", self.partner.id), ("", ""))
        ok, outcome = self.env["ai.kit.toolbox"].with_user(self.user_admin)._execute(
            "search_records", {"model": "res.partner"},
        )
        self.assertFalse(ok)
        self.assertIn("excluded", outcome["result"])

    def test_local_only_rule(self):
        self.rule("res.partner", ["email"], mode="local_only")
        engine = self.env["ai.kit.engine"].with_user(self.user_admin)
        cloud = engine._build_record_context("res.partner", self.partner.id)[1]
        local = engine.with_context(ai_kit_local=True)._build_record_context("res.partner", self.partner.id)[1]
        self.assertNotIn("context@example.com", cloud)
        self.assertIn("context@example.com", local)
        # A local model with a cloud fallback is not local.
        self.cloud_provider.is_local = True
        self.assertTrue(engine._is_local_chain(self.cloud_model))
        other = self.env["ai.kit.provider"].create({"name": "Other cloud", "preset": "openai", "api_key": "k"})
        fallback = self.env["ai.kit.model"].create({"provider_id": other.id, "name": "F", "code": "f"})
        self.cloud_model.fallback_model_id = fallback
        self.assertFalse(engine._is_local_chain(self.cloud_model))
        conversation = self.env["ai.kit.conversation"].with_user(self.user_admin).create({})
        turn = conversation._prepare_turn("Hi", context={"res_model": "res.partner", "res_id": self.partner.id})
        self.assertFalse(turn["local"])
        self.assertNotIn("context@example.com", json.dumps(turn["messages"]))

    def test_rules_are_for_administrators(self):
        from odoo.exceptions import AccessError  # noqa: PLC0415
        with self.assertRaises(AccessError):
            self.env["ai.kit.data.rule"].with_user(self.user_manager).search([])
