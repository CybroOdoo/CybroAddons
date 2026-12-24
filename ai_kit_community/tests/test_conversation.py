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

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import HTTP_REQUEST, AiKitCommon, FakeResponse


@tagged("post_install", "-at_install")
class TestConversation(AiKitCommon):

    def conversation(self, user=None):
        return self.env["ai.kit.conversation"].with_user(user or self.user_ai).create({})

    def test_turn(self):
        conversation = self.conversation()
        result = conversation.send_message("What is the capital of France?\nPlease be brief.")
        self.assertEqual(result["title"], "What is the capital of France?")
        self.assertEqual([m["role"] for m in result["messages"]], ["user", "assistant"])
        answer = result["messages"][1]
        self.assertEqual((answer["content"], answer["state"]), ("Mock answer", "done"))
        self.assertGreater(answer["tokens"], 0)
        self.assertEqual(conversation.model_id, self.model)
        self.assertEqual(len(conversation.get_messages()), 2)
        conversation.send_message("And of Spain?")
        self.assertEqual(conversation.name, "What is the capital of France?", "Only the first question names it")

    def test_empty_and_oversized_messages(self):
        conversation = self.conversation()
        with self.assertRaises(UserError):
            conversation.send_message("   ")
        with self.assertRaises(UserError):
            conversation.send_message("x" * 100_001)
        self.assertFalse(conversation.message_ids)

    def test_history_sent_to_provider(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        self.env["ir.config_parameter"].set_int("ai_kit_community.history_limit", 4)
        conversation = self.conversation()
        body = {"choices": [{"message": {"content": "answer"}}]}
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, body)) as request:
            for index in range(4):
                conversation.send_message(f"question {index}")
        sent = request.call_args.kwargs["json"]["messages"]
        self.assertEqual([m["role"] for m in sent], ["system", "user", "assistant", "user"])
        self.assertEqual(sent[1]["content"], "question 2", "Older turns are dropped and history starts with a question")
        self.assertEqual(sent[-1]["content"], "question 3")

    def test_failed_answers_are_not_resent(self):
        conversation = self.conversation()
        conversation.send_message("first")
        conversation.message_ids[-1].write({"state": "error", "content": "partial"})
        conversation.send_message("second")
        sent = conversation._provider_messages()
        self.assertEqual([m["role"] for m in sent], ["system", "user", "assistant"])
        self.assertEqual(sent[1]["content"], "first\n\nsecond", "Consecutive questions are merged into one turn")

    def test_record_context(self):
        self.partner.message_post(body="Customer asked for a quote", message_type="comment", subtype_xmlid="mail.mt_comment")
        conversation = self.conversation()
        conversation.send_message("Summarise", context={"res_model": "res.partner", "res_id": self.partner.id})
        question = conversation.message_ids[0]
        self.assertEqual(question.context_label, "Contact: Context Partner")
        self.assertIn("Email: context@example.com", question.context_text)
        self.assertNotIn("False", question.context_text, "Empty fields are left out")
        self.assertNotIn(": 0", question.context_text, "Zero values are left out")
        self.assertEqual(question.context_text.splitlines().count("Name: Context Partner"), 1)
        self.assertEqual(question.context_text.splitlines()[:2], ["Document type: Contact", "Name: Context Partner"])
        self.assertIn("Prefers email contact", question.context_text)
        self.assertNotIn("<p>", question.context_text)
        self.assertIn("Customer asked for a quote", question.context_text)
        sent = conversation._provider_messages()
        self.assertTrue(sent[1]["content"].startswith("<record_context>\n"))
        self.assertTrue(sent[1]["content"].endswith("</record_context>\n\nSummarise"))
        self.assertEqual(conversation.get_messages()[0]["content"], "Summarise", "The snapshot is not shown as the question")

    def test_record_context_without_thread(self):
        self.partner.message_post(body="Hidden discussion", message_type="comment", subtype_xmlid="mail.mt_comment")
        engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        _label, text = engine._build_record_context("res.partner", self.partner.id, include_thread=False)
        self.assertNotIn("Hidden discussion", text)

    def test_record_context_respects_access(self):
        engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        self.assertEqual(engine._build_record_context("ir.config_parameter", 1), ("", ""))
        self.assertEqual(engine._build_record_context("ai.kit.usage", 999999), ("", ""))
        self.assertEqual(engine._build_record_context("no.such.model", 1), ("", ""))
        self.assertEqual(engine._build_record_context("res.partner", False), ("", ""))
        private = self.env["ai.kit.conversation"].with_user(self.user_other).create({"name": "Private chat"})
        self.assertEqual(engine._build_record_context("ai.kit.conversation", private.id), ("", ""))
        conversation = self.conversation()
        conversation.send_message("Tell me", context={"res_model": "ai.kit.conversation", "res_id": private.id})
        question = conversation.message_ids[0]
        self.assertFalse(question.context_text)
        self.assertFalse(question.res_model)

    def test_record_context_skips_secrets(self):
        engine = self.env["ai.kit.engine"].with_user(self.user_admin)
        _label, text = engine._build_record_context("ai.kit.provider", self.cloud_provider.id)
        self.assertIn("Cloud Provider", text)
        self.assertNotIn("sk-shared-secret", text)
        _label, text = engine._build_record_context("res.users", self.user_ai.id)
        self.assertNotIn("Password", text)
        partner_fields = self.env["res.partner"]._fields
        self.assertTrue(engine._is_sensitive_field(partner_fields["image_1920"]))
        self.assertFalse(engine._is_sensitive_field(partner_fields["name"]))

    def test_regenerate(self):
        conversation = self.conversation()
        conversation.send_message("Question")
        first_answer = conversation.message_ids[-1]
        turn = conversation._prepare_turn("", regenerate=True)
        self.assertFalse(first_answer.exists())
        self.assertEqual(conversation.message_ids.mapped("role"), ["user", "assistant"])
        self.assertEqual(conversation.message_ids[-1].id, turn["assistant_message_id"])
        self.assertEqual(conversation.message_ids[-1].state, "pending")
        self.assertEqual(turn["messages"][-1], {"role": "user", "content": "Question"})
        with self.assertRaises(UserError):
            self.conversation()._prepare_turn("", regenerate=True)

    def test_prepare_turn_is_plain_data(self):
        turn = self.conversation()._prepare_turn("Hello")
        self.assertEqual(turn["specs"][0].kind, "mock")
        self.assertEqual(turn["specs"][0].model_id, self.model.id)
        self.assertEqual(turn["messages"][-1], {"role": "user", "content": "Hello"})
        self.assertFalse(turn["warning"])

    def test_export_markdown(self):
        conversation = self.conversation()
        conversation.send_message("Export me", context={"res_model": "res.partner", "res_id": self.partner.id})
        text = conversation.export_markdown()
        self.assertTrue(text.startswith("# Export me\n"))
        self.assertIn("## You", text)
        self.assertIn("_Contact: Context Partner_", text)
        self.assertIn("Mock answer", text)

    def test_post_to_record(self):
        conversation = self.conversation(self.user_admin)
        conversation.send_message("Draft a note", context={"res_model": "res.partner", "res_id": self.partner.id})
        answer = conversation.message_ids[-1]
        answer.action_post_to_record("<p>Hello <strong>there</strong><script>alert(1)</script></p>", as_note=True)
        note = self.partner.message_ids[0]
        self.assertIn("<strong>there</strong>", note.body)
        self.assertNotIn("script", note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertEqual(note.author_id, self.user_admin.partner_id)
        answer.action_post_to_record("<p>Sent</p>", as_note=False)
        self.assertEqual(self.partner.message_ids[0].subtype_id, self.env.ref("mail.mt_comment"))
        with self.assertRaises(UserError):
            answer.action_post_to_record("<p> </p>")

    def test_post_to_record_needs_a_document(self):
        conversation = self.conversation()
        conversation.send_message("No document here")
        with self.assertRaises(UserError):
            conversation.message_ids[-1].action_post_to_record("<p>text</p>")

    def test_prompt_rendering(self):
        prompt = self.env["ai.kit.prompt"].create({
            "name": "Greet",
            "content": "Write to {{record.name}} <{{ record.email }}> from {{user.name}} at {{company.name}} on {{today}}. "
                       "{{record.no_such_field}} {{record.user_id.password}} {{unknown.thing}} {{selection}}",
            "user_id": False,
        })
        text = prompt.with_user(self.user_ai).render_for_panel("res.partner", self.partner.id, selection="picked")
        self.assertIn("Write to Context Partner <context@example.com>", text)
        self.assertIn(f"from {self.user_ai.name} at {self.company.name}", text)
        self.assertIn("{{record.no_such_field}}", text, "Unknown placeholders stay visible")
        self.assertIn("{{unknown.thing}}", text)
        self.assertNotIn("{{record.user_id.password}}", text, "Sensitive fields render empty")
        self.assertTrue(text.endswith("picked"))
        without_record = prompt.with_user(self.user_ai).render_for_panel()
        self.assertIn("{{record.name}}", without_record)

    def test_prompt_rendering_respects_access(self):
        private = self.env["ai.kit.conversation"].with_user(self.user_other).create({"name": "Private chat"})
        prompt = self.env["ai.kit.prompt"].create({"name": "Leak", "content": "Title: {{record.name}}", "user_id": False})
        text = prompt.with_user(self.user_ai).render_for_panel("ai.kit.conversation", private.id)
        self.assertNotIn("Private chat", text)

    def test_prompts_for_panel(self):
        Prompt = self.env["ai.kit.prompt"]
        Prompt.search([]).action_archive()
        partner_model = self.env["ir.model"]._get("res.partner")
        Prompt.create([
            {"name": "Generic", "content": "x", "user_id": False, "sequence": 2, "command": "gen"},
            {"name": "Partner only", "content": "x", "user_id": False, "sequence": 1, "model_ids": [(6, 0, partner_model.ids)]},
            {"name": "Editor", "content": "x", "user_id": False, "usage": "writing"},
            {"name": "Someone else's", "content": "x", "user_id": self.user_other.id},
        ])
        panel = Prompt.with_user(self.user_ai)
        self.assertEqual([p["name"] for p in panel.get_for_panel("chat", "res.partner")], ["Partner only", "Generic"])
        self.assertEqual([p["name"] for p in panel.get_for_panel("chat", "res.users")], ["Generic"])
        self.assertEqual([p["name"] for p in panel.get_for_panel("chat")], ["Generic"])
        self.assertEqual(panel.get_for_panel("chat")[0]["command"], "gen")
        self.assertEqual([p["name"] for p in panel.get_for_panel("writing")], ["Editor"])

    def test_default_prompts_are_shared(self):
        prompt = self.env.ref("ai_kit_community.ai_kit_prompt_summarise_record")
        self.assertFalse(prompt.user_id)
        self.assertIn(prompt.id, [p["id"] for p in self.env["ai.kit.prompt"].with_user(self.user_ai).get_for_panel("chat")])
