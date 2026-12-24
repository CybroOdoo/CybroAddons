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

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import HTTP_REQUEST, AiKitCommon, FakeResponse


@tagged("post_install", "-at_install")
class TestSecurity(AiKitCommon):

    def test_api_key_hidden_from_non_admins(self):
        for user in (self.user_ai, self.user_manager):
            provider = self.cloud_provider.with_user(user)
            with self.subTest(user=user.login):
                self.assertEqual(provider.name, "Cloud Provider")
                self.assertTrue(provider.has_api_key)
                with self.assertRaises(AccessError):
                    provider.api_key  # noqa: B018
                with self.assertRaises(AccessError):
                    provider.read(["api_key"])
                with self.assertRaises(AccessError):
                    provider.extra_headers  # noqa: B018
                with self.assertRaises(AccessError):
                    self.env["ai.kit.provider"].with_user(user).search_read([], ["name", "api_key"])
                self.assertNotIn("api_key", self.env["ai.kit.provider"].with_user(user).fields_get())
                self.assertNotIn("sk-shared-secret", str(provider.read()))
                with self.assertRaises(AccessError):
                    self.env["ai.kit.provider"].with_user(user).search([("api_key", "like", "sk-")])
        self.assertEqual(self.cloud_provider.with_user(self.user_admin).api_key, "sk-shared-secret")

    def test_only_admin_configures_providers(self):
        for user in (self.user_ai, self.user_manager):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self.cloud_provider.with_user(user).write({"base_url": "https://evil.example.com"})
                with self.assertRaises(AccessError):
                    self.env["ai.kit.provider"].with_user(user).create({"name": "X", "preset": "mock"})
                with self.assertRaises(AccessError):
                    self.model.with_user(user).write({"input_price": 0})
                with self.assertRaises(AccessError):
                    self.cloud_provider.with_user(user).unlink()
        self.cloud_provider.with_user(self.user_admin).write({"timeout": 30})
        with patch(HTTP_REQUEST, side_effect=AssertionError("no call may be made")):
            for user in (self.user_ai, self.user_manager):
                with self.assertRaises(AccessError):
                    self.cloud_provider.with_user(user).action_fetch_models()
                with self.assertRaises(AccessError):
                    self.cloud_provider.with_user(user).action_test_connection()
        with self.assertRaises(AccessError):
            self.cloud_provider.with_user(self.user_plain).read(["name"])

    def test_people_outside_ai_kit_get_nothing(self):
        """Every entry point shown in other apps refuses a user who is not in the AI Kit group."""
        partner = self.env["res.partner"].create({"name": "Outside Partner"})
        field = self.env["ir.model.fields"]._get("res.partner", "function")
        smart = self.env["ai.kit.smart.field"].create({
            "name": "Job", "model_id": field.model_id.id, "field_id": field.id, "prompt": "Guess the job title.",
        })
        self.env["ai.kit.extract.template"]._ensure_defaults()
        template = self.env["ai.kit.extract.template"].search([("key", "=", "contact_card")])
        self.assertTrue(template)
        self.env.invalidate_all()
        portal = new_test_user(self.env, login="ai_portal", groups="base.group_portal")
        for user in (self.user_plain, portal):
            def model(name, user=user):
                return self.env[name].with_user(user)
            calls = {
                "writing": lambda: model("ai.kit.engine").generate_text("write", instruction="hello"),
                "search": lambda: model("ai.kit.engine").nl_search("res.partner", "companies"),
                "model picker": lambda: model("ai.kit.engine").get_model_choices("search"),
                "image": lambda: model("ai.kit.media").generate_image("a chair", res_model="res.partner", res_id=partner.id),
                "voice": lambda: model("ai.kit.media")._transcribe("a.webm", "audio/webm", b"1234"),
                "read aloud": lambda: model("ai.kit.media")._speak("hello"),
                "chat": lambda: model("ai.kit.conversation").create({})._prepare_turn("hello"),
                "quick actions": lambda: model("ai.kit.quick.action").get_for_model("res.partner"),
                "templates": lambda: model("ai.kit.extract.template").get_for_upload(),
                "upload": lambda: model("ai.kit.extraction").upload(template.id, text="Jane Reader"),
                "smart badge": lambda: model("ai.kit.smart.field").browse(smart.id).get_state(partner.id),
                "smart fill": lambda: model("ai.kit.smart.field").browse(smart.id).action_generate(partner.id),
                "data flow": lambda: model("ai.kit.provider").get_data_flow(),
                "provider models": lambda: model("ai.kit.provider").browse(self.provider.id).action_open_models(),
                "assistants": lambda: model("ai.kit.assistant").get_for_panel(),
                "knowledge": lambda: model("ai.kit.collection").get_for_panel(),
                "dashboard": lambda: model("ai.kit.dashboard").get_dashboard(),
            }
            with patch(HTTP_REQUEST, side_effect=AssertionError("no call may be made")):
                for label, call in calls.items():
                    with self.subTest(user=user.login, entry=label), self.assertRaises(AccessError):
                        call()
            self.assertEqual(model("ai.kit.engine").get_client_config(), {"enabled": False})

    def test_config_parameters_not_reachable(self):
        with self.assertRaises(AccessError):
            self.env["ir.config_parameter"].with_user(self.user_ai).set_bool("ai_kit_community.disabled", True)

    def test_personal_key(self):
        Key = self.env["ai.kit.user.key"].with_user(self.user_ai)
        with self.assertRaises(ValidationError):
            Key.create({"provider_id": self.cloud_provider.id, "new_api_key": "sk-mine"})
        self.cloud_provider.allow_personal_keys = True
        key = Key.create({"provider_id": self.cloud_provider.id, "new_api_key": "sk-mine"})
        self.assertTrue(key.has_api_key)
        self.assertFalse(key.new_api_key, "A stored key is never shown again")
        with self.assertRaises(AccessError):
            key.api_key  # noqa: B018
        self.assertNotIn("sk-mine", str(key.read()))
        self.assertFalse(self.env["ai.kit.user.key"].with_user(self.user_other).search([]))
        with self.assertRaises(AccessError):
            key.with_user(self.user_other).write({"new_api_key": "sk-stolen"})
        with self.assertRaises(AccessError):
            Key.create({"provider_id": self.cloud_provider.id, "user_id": self.user_other.id, "new_api_key": "x"})

        self.company.ai_kit_chat_model_id = self.cloud_model
        body = {"choices": [{"message": {"content": "ok"}}]}
        question = [{"role": "user", "content": "Hi"}]
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, body)) as request:
            self.env["ai.kit.engine"].with_user(self.user_ai)._generate("chat", question)
            self.assertEqual(request.call_args.kwargs["headers"]["Authorization"], "Bearer sk-mine")
            self.env["ai.kit.engine"].with_user(self.user_other)._generate("chat", question)
            self.assertEqual(request.call_args.kwargs["headers"]["Authorization"], "Bearer sk-shared-secret")

    def test_conversations_are_private(self):
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Secret question")
        for user in (self.user_other, self.user_manager, self.user_admin):
            with self.subTest(user=user.login):
                self.assertFalse(self.env["ai.kit.conversation"].with_user(user).search([]))
                self.assertFalse(self.env["ai.kit.message"].with_user(user).search([]))
                with self.assertRaises(AccessError):
                    conversation.with_user(user).read(["name"])
                with self.assertRaises(AccessError):
                    conversation.with_user(user).get_messages()
                with self.assertRaises(AccessError):
                    conversation.message_ids.with_user(user).read(["content"])
                with self.assertRaises(AccessError):
                    conversation.with_user(user).send_message("Hijack")
        with self.assertRaises(AccessError):
            self.env["ai.kit.conversation"].with_user(self.user_ai).create({"user_id": self.user_other.id})

    def test_usage_visibility(self):
        self.env["ai.kit.engine"].with_user(self.user_ai)._generate("chat", [{"role": "user", "content": "Hi"}])
        Usage = self.env["ai.kit.usage"]
        self.assertEqual(len(Usage.with_user(self.user_ai).search([])), 1)
        self.assertFalse(Usage.with_user(self.user_other).search([]))
        self.assertEqual(len(Usage.with_user(self.user_manager).search([("user_id", "=", self.user_ai.id)])), 1)
        row = Usage.search([("user_id", "=", self.user_ai.id)])
        for user in (self.user_ai, self.user_manager):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    row.with_user(user).write({"cost": 0})
                with self.assertRaises(AccessError):
                    Usage.with_user(user).create({"feature": "chat", "company_id": self.company.id})
                with self.assertRaises(AccessError):
                    row.with_user(user).unlink()

    def test_budgets_admin_only(self):
        budget = self.env["ai.kit.budget"].create({"name": "Cap", "amount": 5})
        with self.assertRaises(AccessError):
            budget.with_user(self.user_ai).read(["name"])
        self.assertEqual(budget.with_user(self.user_manager).name, "Cap")
        with self.assertRaises(AccessError):
            budget.with_user(self.user_manager).write({"amount": 500})
        budget.with_user(self.user_admin).write({"amount": 6})

    def test_prompt_rules(self):
        Prompt = self.env["ai.kit.prompt"]
        shared = Prompt.create({"name": "Shared", "content": "x", "user_id": False})
        mine = Prompt.with_user(self.user_ai).create({"name": "Mine", "content": "x"})
        self.assertEqual(mine.user_id, self.user_ai)
        visible = Prompt.with_user(self.user_other).search([("id", "in", (shared | mine).ids)])
        self.assertEqual(visible, shared)
        with self.assertRaises(AccessError):
            shared.with_user(self.user_ai).write({"content": "changed"})
        with self.assertRaises(AccessError):
            Prompt.with_user(self.user_ai).create({"name": "Sneaky shared", "content": "x", "user_id": False})
        shared.with_user(self.user_manager).write({"content": "changed"})
        with self.assertRaises(AccessError):
            mine.with_user(self.user_manager).write({"content": "changed"})

    def test_multi_company_isolation(self):
        other_company = self.env["res.company"].create({"name": "Other AI Company"})
        private = self.env["ai.kit.provider"].create({
            "name": "Other company provider", "preset": "mock", "company_id": other_company.id,
        })
        private_model = self.env["ai.kit.model"].create({"provider_id": private.id, "name": "P", "code": "p"})
        Model = self.env["ai.kit.model"].with_user(self.user_ai)
        self.assertNotIn(private_model, Model.search([]))
        self.assertIn(self.model, Model.search([]), "Providers without a company are shared")
        with self.assertRaises(AccessError):
            private_model.with_user(self.user_ai).read(["name"])
        engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        self.assertEqual(
            engine._select_model("chat", private_model), self.model,
            "A model of another company is never used, even when asked for explicitly",
        )

    def test_user_settings_are_personal(self):
        setting = self.env["ai.kit.user.setting"].with_user(self.user_ai).create({"custom_instructions": "mine"})
        self.assertFalse(self.env["ai.kit.user.setting"].with_user(self.user_other).search([]))
        with self.assertRaises(AccessError):
            setting.with_user(self.user_other).write({"custom_instructions": "theirs"})
        action = self.env["ai.kit.user.setting"].with_user(self.user_other).action_open_mine()
        self.assertNotEqual(action["res_id"], setting.id)
