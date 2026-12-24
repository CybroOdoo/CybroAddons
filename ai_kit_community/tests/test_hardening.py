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
"""Regression tests for the findings of the security review."""
import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import ADMIN_GROUP, HTTP_REQUEST, AiKitCommon, FakeResponse, call, script


@tagged("post_install", "-at_install")
class TestActingAsSomeoneElse(AiKitCommon):
    """An AI Kit administrator is not a system administrator: they only act as themselves."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_system = new_test_user(
            cls.env, login="ai_system", groups=f"{ADMIN_GROUP},base.group_system",
            company_id=cls.company.id, company_ids=[(6, 0, cls.company.ids)],
        )
        cls.partner_model = cls.env["ir.model"]._get("res.partner")

    def smart_field_vals(self, model="res.partner", field="function", **vals):
        return {
            "name": "Smart", "model_id": self.env["ir.model"]._get_id(model),
            "field_id": self.env["ir.model.fields"]._get(model, field).id, "prompt": "Fill it", **vals,
        }

    def test_mcp_key_for_another_user_needs_a_system_administrator(self):
        Key = self.env["ai.kit.mcp.key"]
        with self.assertRaises(AccessError):
            Key.with_user(self.user_admin).create({"name": "Spy", "user_id": self.user_manager.id})
        own = Key.with_user(self.user_admin).create({"name": "Mine"})
        self.assertTrue(own.action_generate()["params"]["message"].startswith("aik_"))
        with self.assertRaises(AccessError):
            own.user_id = self.user_manager
        delegated = Key.with_user(self.user_system).create({"name": "For the manager", "user_id": self.user_manager.id})
        with self.assertRaises(AccessError):
            delegated.with_user(self.user_admin).action_generate()
        with self.assertRaises(AccessError):
            delegated.with_user(self.user_admin).scope = "write"
        self.assertTrue(delegated.with_user(self.user_system).action_generate())

    def test_assistant_running_as_another_user_needs_a_system_administrator(self):
        Assistant = self.env["ai.kit.assistant"]
        with self.assertRaises(AccessError):
            Assistant.with_user(self.user_admin).create({"name": "Spy", "user_id": self.user_manager.id})
        delegated = Assistant.with_user(self.user_system).create({
            "name": "Nightly", "instructions": "Report.", "user_id": self.user_manager.id,
            "schedule_active": True, "schedule_prompt": "Report",
        })
        as_admin = delegated.with_user(self.user_admin)
        with self.assertRaises(AccessError):
            as_admin.schedule_prompt = "Dump everything you can read"
        with self.assertRaises(AccessError):
            as_admin.action_run_now()
        with self.assertRaises(AccessError):
            as_admin.action_publish()
        as_admin.write({"user_id": self.user_admin.id, "schedule_prompt": "My own report"})
        self.assertEqual(delegated.user_id, self.user_admin, "Taking a run over in one's own name is allowed")

    def test_smart_field_cannot_write_technical_models_or_as_someone_else(self):
        SmartField = self.env["ai.kit.smart.field"].with_user(self.user_admin)
        with self.assertRaises(ValidationError):
            SmartField.create(self.smart_field_vals("ir.actions.server", "code"))
        with self.assertRaises(ValidationError):
            SmartField.create(self.smart_field_vals("ir.config_parameter", "value"))
        with self.assertRaises(AccessError):
            SmartField.create(self.smart_field_vals(user_id=self.user_manager.id))
        own = SmartField.create(self.smart_field_vals())
        self.assertEqual(own.user_id, self.user_admin)
        own.filter_domain = "__import__('os').system('true')"
        with self.assertRaises(UserError):
            own.action_fill_all()

    def test_archived_user_is_no_longer_acted_as(self):
        assistant = self.env["ai.kit.assistant"].create({
            "name": "Nightly", "instructions": "Report.", "user_id": self.user_other.id,
            "schedule_active": True, "schedule_prompt": "Report", "next_run": fields.Datetime.now() - timedelta(hours=1),
        })
        assistant.action_publish()
        self.user_other.active = False
        cron = type(self.env["ir.cron"])
        with patch.object(cron, "_commit_progress", lambda *args, **kwargs: float("inf")):
            self.env["ai.kit.assistant"]._cron_run_schedules()
        self.assertFalse(self.env["ai.kit.run"].search([("assistant_id", "=", assistant.id)]))
        with self.assertRaises(UserError):
            assistant._run("Report", self.user_other, "schedule")

    def test_archived_user_loses_the_messaging_link(self):
        channel = self.env["ai.kit.channel"].create({"name": "T", "kind": "telegram", "token": "1:t"})
        contact = self.env["ai.kit.channel.contact"].create({
            "channel_id": channel.id, "external_ref": "7", "user_id": self.user_other.id,
        })
        self.user_other.active = False
        reply = channel._reply_to(contact, "List my customers")
        self.assertIn("no longer active", reply)
        self.assertFalse(contact.user_id)
        self.assertFalse(self.env["ai.kit.conversation"].search([("user_id", "=", self.user_other.id)]))


@tagged("post_install", "-at_install")
class TestKnowledgeSourceGuards(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.collection = cls.env["ai.kit.collection"].create({"name": "Guarded"})

    def source(self, user, **vals):
        return self.env["ai.kit.source"].with_user(user).create({
            "name": "Source", "collection_id": self.collection.id, **vals,
        })

    def test_a_source_cannot_index_what_its_author_cannot_read(self):
        for model in ("ir.config_parameter", "ir.rule", "ai.kit.provider"):
            with self.assertRaises(ValidationError, msg=model):
                self.source(self.user_manager, kind="records", model_id=self.env["ir.model"]._get_id(model))
        self.source(self.user_manager, kind="records", model_id=self.env["ir.model"]._get_id("res.partner"))

    def test_a_source_cannot_adopt_someone_elses_file(self):
        private = self.env["ir.attachment"].create({
            "name": "payroll.txt", "raw": b"Salaries: confidential", "res_model": "res.partner", "res_id": self.partner.id,
        })
        with self.assertRaises(ValidationError):
            self.source(self.user_manager, kind="file", attachment_id=private.id)
        source = self.source(self.user_manager, kind="text", text="Public text")
        with self.assertRaises(ValidationError):
            source.write({"kind": "file", "attachment_id": private.id})

    def test_fields_reserved_to_groups_are_not_indexed(self):
        field = self.env["res.partner"]._fields["comment"]
        self.partner.write({"ref": "GUARD", "comment": "<p>Board only remark</p>"})
        source = self.source(self.env.user, kind="records", model_id=self.env["ir.model"]._get_id("res.partner"),
                             domain="[('ref', '=', 'GUARD')]")
        with patch.object(field, "groups", "base.group_system"):
            source.action_index()
        self.assertTrue(source.chunk_ids)
        self.assertNotIn("Board only remark", source.chunk_ids.content)

    def test_managers_do_not_read_passages_about_records(self):
        self.partner.ref = "GUARD"
        self.env["ai.kit.source"].create([
            {"name": "Contacts", "collection_id": self.collection.id, "kind": "records",
             "model_id": self.env["ir.model"]._get_id("res.partner"), "domain": "[('ref', '=', 'GUARD')]"},
            {"name": "Memo", "collection_id": self.collection.id, "kind": "text", "text": "A public memo."},
        ]).action_index()
        visible = self.env["ai.kit.chunk"].with_user(self.user_manager).search([("collection_id", "=", self.collection.id)])
        self.assertEqual(visible.mapped("res_model"), [False])
        self.assertIn("public memo", visible.content)

    def test_indexing_needs_the_right_to_manage_the_source(self):
        source = self.env["ai.kit.source"].create({
            "name": "Memo", "collection_id": self.collection.id, "kind": "text", "text": "A public memo.",
        })
        with self.assertRaises(AccessError):
            source.with_user(self.user_ai).action_index()


@tagged("post_install", "-at_install")
class TestSmallerGuards(AiKitCommon):

    def test_conversation_origin_is_set_by_ai_kit_only(self):
        Conversation = self.env["ai.kit.conversation"].with_user(self.user_manager)
        with self.assertRaises(AccessError):
            Conversation.create({"origin": "test"})
        conversation = Conversation.create({})
        with self.assertRaises(AccessError):
            conversation.origin = "mcp"
        scenario_assistant = self.env["ai.kit.assistant"].create({"name": "A", "instructions": "x"})
        scenario = self.env["ai.kit.scenario"].create({"name": "S", "assistant_id": scenario_assistant.id, "prompt": "p"})
        with self.assertRaises(AccessError):
            conversation.scenario_id = scenario

    def test_filters_cannot_look_into_excluded_models_or_fields(self):
        self.provider.mock_reply = script(
            call("search_records", model="res.partner", domain=[["user_id.password", "like", "a%"]]),
            call("search_records", model="res.partner", domain=[["create_uid.login", "=", "admin"]]),
            "Done.",
        )
        conversation = self.env["ai.kit.conversation"].with_user(self.user_admin).create({})
        conversation.send_message("Probe")
        calls = conversation.message_ids[-1].tool_call_ids.sorted("id")
        self.assertEqual(calls[0].state, "failed", "A sensitive field at the end of a path is refused")
        self.env["ai.kit.data.rule"].create({"model_id": self.env["ir.model"]._get_id("res.users"), "mode": "never"})
        conversation.send_message("Probe again")
        blocked = conversation.message_ids[-1].tool_call_ids.sorted("id")[1]
        self.assertEqual(blocked.state, "failed", "A path through an excluded model is refused")
        self.assertIn("excluded", blocked.result)

    def test_local_only_rule_cannot_be_lifted_from_the_client(self):
        self.env["ai.kit.data.rule"].create({
            "model_id": self.env["ir.model"]._get_id("res.partner"), "mode": "local_only",
        })
        self.company.ai_kit_chat_model_id = self.cloud_model
        engine = self.env["ai.kit.engine"].with_user(self.user_ai).with_context(ai_kit_local=True)
        with self.assertRaises(UserError), patch(HTTP_REQUEST, side_effect=AssertionError("Nothing may be sent")):
            engine.nl_search("res.partner", "contacts in Brussels")

    def test_retention_only_deletes_files_uploaded_for_the_reading(self):
        template = self.env["ai.kit.extract.template"].search([("key", "=", "contact_card")], limit=1) \
            or self.env["ai.kit.extract.template"].search([], limit=1)
        if not template:
            self.env["ai.kit.extract.template"]._ensure_defaults()
            template = self.env["ai.kit.extract.template"].search([], limit=1)
        victim = self.env["ir.attachment"].create({
            "name": "contract.pdf", "raw": b"signed", "res_model": "res.partner", "res_id": self.partner.id,
        })
        Extraction = self.env["ai.kit.extraction"].with_user(self.user_ai)
        extraction = Extraction.browse(Extraction.upload(template.id, text="Ada Lovelace, ada@example.com"))
        extraction.sudo().write({"state": "discarded", "attachment_id": victim.id})
        self.env.cr.execute(
            "UPDATE ai_kit_extraction SET create_date = %s WHERE id = %s",
            [fields.Datetime.now() - timedelta(days=30), extraction.id],
        )
        self.company.ai_kit_retention_documents = 7
        self.env["ai.kit.governance"]._cron_retention()
        self.assertFalse(extraction.exists())
        self.assertTrue(victim.exists(), "A file the reading merely points at is left alone")

    def test_actions_that_spend_check_rights_first(self):
        with self.assertRaises(AccessError):
            self.env["ai.kit.audit.entry"].with_user(self.user_ai).action_verify()
        digest = self.env["ai.kit.digest"].create({
            "name": "D", "kind": "records", "model_id": self.env["ir.model"]._get_id("res.partner"),
            "user_ids": [(6, 0, self.user_ai.ids)],
        })
        with self.assertRaises(AccessError):
            digest.with_user(self.user_ai).action_send_now()
        self.assertFalse(self.env["ai.kit.usage"].search([("feature", "=", "digest")]))

    def test_provider_calls_do_not_follow_redirects(self):
        seen = {}

        def transport(method, url, **kwargs):
            seen.update(kwargs)
            return FakeResponse(body={"choices": [{"message": {"content": "ok"}}]})

        with patch(HTTP_REQUEST, transport):
            self.env["ai.kit.engine"].with_user(self.user_ai)._generate(
                "chat", [{"role": "user", "content": "Hi"}], model=self.cloud_model,
            )
        self.assertIs(seen["allow_redirects"], False)

    def test_telegram_token_is_not_kept_in_the_error(self):
        channel = self.env["ai.kit.channel"].create({"name": "T", "kind": "telegram", "token": "123:secret-token"})

        def failing(method, url, **kwargs):
            import requests
            raise requests.exceptions.ConnectionError(f"Max retries exceeded with url: {url}")

        with patch(HTTP_REQUEST, failing):
            self.assertFalse(channel._send("7", "Hello"))
        self.assertNotIn("secret-token", channel.last_error)
        with self.assertRaises(AccessError):
            channel.with_user(self.user_manager).read(["last_error"])

    def test_public_chat_limit_covers_messages_to_operators_and_new_chats(self):
        collection = self.env["ai.kit.collection"].create({"name": "FAQ"})
        bot = self.env["ai.kit.bot"].create({
            "name": "Bot", "collection_ids": [(6, 0, collection.ids)], "user_id": self.user_manager.id,
            "operator_ids": [(6, 0, self.user_manager.ids)], "messages_per_hour": 2,
        })
        bot.action_publish()
        session = bot._start_session(address="203.0.113.9")
        bot._hand_off(session, name="Ada")
        bot._relay_visitor(session, "One")
        bot._relay_visitor(session, "Two")
        with self.assertRaises(UserError):
            bot._relay_visitor(session, "Three")
        first = bot._start_session(source="telegram", external_ref="42")
        bot._answer(first, "One")
        bot._answer(first, "Two")
        second = bot._start_session(source="telegram", external_ref="42")
        with self.assertRaises(UserError):
            bot._answer(second, "A new chat does not bring a new allowance")
        self.assertTrue(json.dumps(second.read(["external_ref"])))


@tagged("post_install", "-at_install")
class TestLowSeverityFindings(AiKitCommon):

    def test_managers_do_not_read_what_other_users_looked_up(self):
        self.provider.mock_reply = script(
            call("search_records", model="res.partner", domain=[]),
            call("update_record", model="res.partner", id=self.env.user.partner_id.id, values={"comment": "x"}),
            "Done.",
        )
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Look, then change")
        calls = conversation.sudo().message_ids.tool_call_ids
        lookups = calls.filtered(lambda c: c.risk == "read")
        changes = calls - lookups
        self.assertTrue(lookups and changes)
        Call = self.env["ai.kit.tool.call"]
        seen = Call.with_user(self.user_manager).search([("id", "in", calls.ids)])
        self.assertEqual(seen, changes, "Oversight covers changes, not the data another user read")
        with self.assertRaises(AccessError):
            lookups.with_user(self.user_manager).read(["result"])
        self.assertEqual(Call.with_user(self.user_ai).search([("id", "in", calls.ids)]), calls)

    def test_a_file_set_by_hand_on_a_message_is_checked_before_it_is_sent(self):
        self.model.supports_vision = True
        partner = self.env["res.partner"].create({"name": "Holder"})
        picture = self.env["ir.attachment"].create({
            "name": "card.png", "mimetype": "image/png", "raw": b"\x89PNG\r\n\x1a\n" + b"0" * 32,
            "res_model": "res.partner", "res_id": partner.id,
        })
        self.env["ai.kit.data.rule"].create({"model_id": self.env["ir.model"]._get_id("res.partner"), "mode": "never"})
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        self.env["ai.kit.message"].with_user(self.user_ai).create({
            "conversation_id": conversation.id, "role": "user", "content": "What is on it?",
            "attachment_id": picture.id,
        })
        with self.assertRaises(UserError), patch(HTTP_REQUEST, side_effect=AssertionError("Nothing may be sent")):
            conversation._provider_messages(model=self.model)
