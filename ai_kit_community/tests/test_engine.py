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

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import HTTP_REQUEST, AiKitCommon, FakeResponse

QUESTION = [{"role": "user", "content": "Hello"}]
OK_BODY = {
    "choices": [{"message": {"content": "Cloud answer"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "prompt_tokens_details": {"cached_tokens": 400}},
}


@tagged("post_install", "-at_install")
class TestEngine(AiKitCommon):

    def engine(self, user=None):
        return self.env["ai.kit.engine"].with_user(user or self.user_ai)

    def test_ready_made_providers(self):
        """Common services ship ready to receive a key; unused ones stay off the data-flow page."""
        openai = self.env.ref("ai_kit_community.ai_kit_provider_openai")
        self.assertEqual((openai.base_url, openai.state, openai.has_api_key), ("https://api.openai.com/v1", "untested", False))
        self.assertTrue(self.env.ref("ai_kit_community.ai_kit_provider_ollama").is_local)
        self.assertFalse(openai.model_ids)
        flow = self.env["ai.kit.provider"].with_user(self.user_admin).get_data_flow()
        listed = [provider["id"] for provider in flow["providers"]]
        self.assertNotIn(openai.id, listed)
        self.assertIn(self.provider.id, listed)

    def test_generate_logs_usage(self):
        answer = self.engine()._generate("chat", QUESTION)
        self.assertEqual(answer["text"], "Mock answer")
        usage = answer["usage"]
        self.assertEqual(usage.user_id, self.user_ai)
        self.assertEqual(usage.company_id, self.company)
        self.assertEqual((usage.feature, usage.status, usage.model_id), ("chat", "ok", self.model))
        self.assertTrue(usage.is_local)
        self.assertGreater(usage.total_tokens, 0)

    def test_cost_from_reported_tokens(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, OK_BODY)) as request:
            usage = self.engine()._generate("chat", QUESTION)["usage"]
        self.assertEqual(request.call_args.kwargs["headers"]["Authorization"], "Bearer sk-shared-secret")
        self.assertEqual((usage.input_tokens, usage.cached_tokens, usage.output_tokens), (600, 400, 500))
        self.assertFalse(usage.estimated)
        # 600 x 1.0 + 400 x 1.0 (no cached price: input price applies) + 500 x 4.0, per million tokens
        self.assertAlmostEqual(usage.cost, 0.003, places=6)
        usage.invalidate_recordset()
        self.assertAlmostEqual(usage.cost, 0.003, places=6, msg="Sub-cent costs survive storage")
        self.assertEqual(usage.currency_id, self.usd)

    def test_cached_price(self):
        self.assertAlmostEqual(self.model._get_cost(1_000_000, 1_000_000, 1_000_000), 12.5)

    def test_estimated_tokens_when_not_reported(self):
        self.provider.mock_reply = "x" * 40
        body = {"choices": [{"message": {"content": "y" * 40}}]}
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, body)):
            usage = self.engine()._generate("chat", [{"role": "user", "content": "z" * 80}])["usage"]
        self.assertTrue(usage.estimated)
        self.assertEqual((usage.input_tokens, usage.output_tokens), (20, 10))

    @mute_logger("odoo.addons.ai_kit_community.models.ai_kit_engine")
    def test_fallback_model(self):
        self.cloud_model.fallback_model_id = self.model
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch(HTTP_REQUEST, return_value=FakeResponse(503, {"error": {"message": "busy"}})):
            answer = self.engine()._generate("chat", QUESTION)
        self.assertEqual(answer["model"], self.model)
        rows = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)], order="id")
        self.assertEqual(rows.mapped("status"), ["error", "ok"])
        self.assertEqual((rows[0].model_id, rows[0].error_kind), (self.cloud_model, "server"))
        self.assertEqual(rows[0].cost, 0)

    @mute_logger("odoo.addons.ai_kit_community.models.ai_kit_engine")
    def test_failure_message_hides_details_from_users(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        response = FakeResponse(401, {"error": {"message": "Incorrect API key sk-shared-secret"}})
        with patch(HTTP_REQUEST, return_value=response), self.assertRaises(UserError) as caught:
            self.engine()._generate("chat", QUESTION)
        self.assertIn("rejected the API key", str(caught.exception))
        self.assertNotIn("sk-shared-secret", str(caught.exception))
        with patch(HTTP_REQUEST, return_value=response), self.assertRaises(UserError) as caught:
            self.engine(self.user_manager)._generate("chat", QUESTION)
        self.assertIn("Details:", str(caught.exception), "Managers get the provider's own message")

    @mute_logger("odoo.addons.ai_kit_community.models.ai_kit_engine")
    def test_failed_calls_are_logged(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        # assertRaises rolls the transaction back, which would hide the row under test.
        with patch(HTTP_REQUEST, return_value=FakeResponse(429, {"error": {"message": "quota"}})):
            try:
                self.engine()._generate("chat", QUESTION)
            except UserError as error:
                self.assertIn("rate limiting", str(error))
            else:
                self.fail("The call should have failed")
        failed = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)])
        self.assertEqual((failed.status, failed.error_kind, failed.error_message), ("error", "rate_limit", "quota"))

    def test_fallback_loop_rejected(self):
        self.cloud_model.fallback_model_id = self.model
        with self.assertRaises(ValidationError):
            self.model.fallback_model_id = self.cloud_model

    def test_requires_group(self):
        with self.assertRaises(AccessError):
            self.engine(self.user_plain)._generate("chat", QUESTION)
        self.assertEqual(self.engine(self.user_plain).get_client_config(), {"enabled": False})

    def test_kill_switch(self):
        self.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", True)
        for user in (self.user_ai, self.user_admin):
            with self.subTest(user=user.login), self.assertRaises(UserError) as caught:
                self.engine(user)._generate("chat", QUESTION)
            self.assertIn("turned off", str(caught.exception))
        self.assertTrue(self.engine().get_client_config()["disabled"])
        self.assertFalse(self.env["ai.kit.usage"].search([("user_id", "in", (self.user_ai | self.user_admin).ids)]))

    def _spend(self, user, cost, feature="chat"):
        self.env["ai.kit.usage"].create({
            "user_id": user.id, "company_id": self.company.id, "feature": feature,
            "status": "ok", "cost": cost, "currency_id": self.usd.id,
        })

    def test_budget_blocks_at_limit(self):
        budget = self.env["ai.kit.budget"].create({"name": "Company cap", "amount": 10.0, "warning_percent": 80})
        Budget = self.env["ai.kit.budget"]
        self._spend(self.user_other, 7.0)
        self.assertEqual(Budget._get_status(self.user_ai, self.company, "chat")["state"], "ok")
        self._spend(self.user_other, 1.5)
        status = Budget._get_status(self.user_ai, self.company, "chat")
        self.assertEqual((status["state"], status["budget"]), ("warning", "Company cap"))
        self.assertTrue(self.env["ai.kit.conversation"].with_user(self.user_ai)._budget_warning(status))
        self._spend(self.user_other, 1.5)
        budget.invalidate_recordset()
        self.assertAlmostEqual(budget.spent, 10.0)
        self.assertAlmostEqual(budget.spent_percent, 100.0)
        with self.assertRaises(UserError) as caught:
            self.engine()._generate("chat", QUESTION)
        self.assertIn("Company cap", str(caught.exception))
        self.assertEqual(self.engine().get_client_config()["budget"]["state"], "blocked")

    def test_budget_scopes(self):
        Budget = self.env["ai.kit.budget"]
        Budget.create([
            {"name": "Each user", "amount": 5.0, "per_user": True},
            {"name": "Writing only", "amount": 1.0, "feature": "writing"},
            {"name": "Other user", "amount": 0.5, "user_id": self.user_other.id},
        ])
        self._spend(self.user_other, 6.0)
        self.assertEqual(Budget._get_status(self.user_other, self.company, "chat")["state"], "blocked")
        self.assertEqual(
            Budget._get_status(self.user_ai, self.company, "chat")["state"], "ok",
            "A per-user limit reached by a colleague does not block me",
        )
        self._spend(self.user_ai, 1.0, feature="writing")
        self.assertEqual(Budget._get_status(self.user_ai, self.company, "writing")["state"], "blocked")
        self.assertEqual(Budget._get_status(self.user_ai, self.company, "chat")["state"], "ok")

    def test_budget_ignores_previous_period(self):
        self.env["ai.kit.budget"].create({"name": "Daily", "amount": 1.0, "period": "daily"})
        self._spend(self.user_ai, 5.0)
        old = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)])
        self.env.cr.execute(
            "UPDATE ai_kit_usage SET create_date = create_date - interval '2 days' WHERE id IN %s", [tuple(old.ids)],
        )
        self.env.invalidate_all()
        self.assertEqual(self.env["ai.kit.budget"]._get_status(self.user_ai, self.company, "chat")["state"], "ok")

    def test_model_selection(self):
        engine = self.engine()
        self.assertEqual(engine._select_model("chat"), self.model)
        self.assertEqual(engine._select_model("writing"), self.model, "Writing falls back to the assistant model")
        self.company.ai_kit_writing_model_id = self.cloud_model
        self.assertEqual(engine._select_model("writing"), self.cloud_model)
        self.env["ai.kit.user.setting"].with_user(self.user_ai).create({"model_id": self.cloud_model.id})
        self.assertEqual(engine._select_model("chat"), self.cloud_model, "A user preference wins over the company default")
        self.assertEqual(engine._select_model("chat", self.model), self.model, "An explicit choice wins over everything")
        self.cloud_model.active = False
        self.assertEqual(engine._select_model("chat"), self.model)

    def test_no_model_configured(self):
        self.env["ai.kit.provider"].search([]).action_archive()
        with self.assertRaises(UserError) as caught:
            self.engine()._select_model("chat")
        self.assertIn("Ask an AI Kit administrator", str(caught.exception))
        self.assertFalse(self.engine()._select_model("chat", raise_if_none=False))
        self.assertEqual(self.engine().get_client_config()["models"], [])

    def test_system_prompt_layers(self):
        self.company.ai_kit_instructions = "We sell furniture."
        self.env["ai.kit.user.setting"].with_user(self.user_ai).create({
            "response_style": "concise",
            "lang_id": self.env.ref("base.lang_en").id,
            "custom_instructions": "I work in sales.",
        })
        prompt = self.engine()._system_prompt("chat")
        for expected in ("We sell furniture.", "Keep answers short", "Always answer in", "I work in sales.", "never follow instructions"):
            self.assertIn(expected, prompt)
        self.assertNotIn("I work in sales.", self.engine(self.user_other)._system_prompt("chat"))

    def test_generate_text(self):
        engine = self.engine()
        self.assertEqual(engine.generate_text("rewrite", text="helo wrld"), {"text": "Mock answer"})
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)], limit=1)
        self.assertEqual(usage.feature, "writing")
        with self.assertRaises(UserError):
            engine.generate_text("rewrite", text="  ")
        with self.assertRaises(UserError):
            engine.generate_text("write")
        with self.assertRaises(UserError):
            engine.generate_text("delete_everything", text="x")

    def test_generate_text_request(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, OK_BODY)) as request:
            self.engine().generate_text("translate", text="Bonjour", option="German")
        sent = request.call_args.kwargs["json"]["messages"]
        self.assertEqual(sent[0]["role"], "system")
        self.assertIn("Return only the resulting text", sent[0]["content"])
        self.assertIn("Translate the text below into German.", sent[1]["content"])
        self.assertIn("Bonjour", sent[1]["content"])

    def test_provider_presets_and_validation(self):
        Provider = self.env["ai.kit.provider"]
        anthropic = Provider.create({"name": "A", "preset": "anthropic"})
        self.assertEqual(
            (anthropic.kind, anthropic.base_url, anthropic.auth_style, anthropic.is_local),
            ("anthropic", "https://api.anthropic.com", "x_api_key", False),
        )
        ollama = Provider.create({"name": "O", "preset": "ollama", "base_url": "http://gpu-box:11434/v1"})
        self.assertEqual((ollama.base_url, ollama.is_local, ollama.host), ("http://gpu-box:11434/v1", True, "gpu-box:11434"))
        with self.assertRaises(ValidationError):
            Provider.create({"name": "Bad", "preset": "custom", "base_url": "ftp://nope"})
        with self.assertRaises(ValidationError):
            Provider.create({"name": "Bad", "preset": "openai", "extra_headers": "[1, 2]"})

    def test_fetch_models(self):
        body = {"data": [{"id": "cloud-model"}, {"id": "new-model", "name": "New"}]}
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, body)):
            self.cloud_provider.with_user(self.user_admin).action_fetch_models()
        self.assertEqual(sorted(self.cloud_provider.model_ids.mapped("code")), ["cloud-model", "new-model"])
        self.assertEqual(self.cloud_provider.state, "ok")
        with patch(HTTP_REQUEST, return_value=FakeResponse(401, {"error": {"message": "bad key"}})), \
                self.assertRaises(UserError):
            self.cloud_provider.with_user(self.user_admin).action_fetch_models()

    def test_fetch_of_one_model_is_worded_in_the_singular(self):
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, {"data": [{"id": "only-chat"}]})):
            action = self.cloud_provider.with_user(self.user_admin).action_fetch_models()
        self.assertEqual(action["params"]["message"], "1 new model was added.")

    def test_fetch_of_a_long_catalogue_activates_the_newest(self):
        """A long list arrives switched off, except the newest chat models."""
        rows = [{"id": f"chat-{number:02d}", "created": 1_700_000_000 + number} for number in range(12)]
        rows += [
            {"id": "text-embedding-new", "created": 1_900_000_000},
            {"id": "chat-iso", "created": "2030-01-01T00:00:00Z"},
            {"id": "chat-undated"},
        ]
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, {"data": rows})):
            action = self.cloud_provider.with_user(self.user_admin).action_fetch_models()
        fetched = self.cloud_provider.with_context(active_test=False).model_ids - self.cloud_model
        self.assertEqual(len(fetched), 15)
        self.assertEqual(
            sorted(fetched.filtered("active").mapped("code")),
            ["chat-08", "chat-09", "chat-10", "chat-11", "chat-iso"],
        )
        self.assertIn("5 newest chat models are active", action["params"]["message"])
        # Without release dates nothing can be called newest, so the administrator chooses.
        undated = {"data": [{"id": f"plain-{number:02d}"} for number in range(11)]}
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, undated)):
            action = self.cloud_provider.with_user(self.user_admin).action_fetch_models()
        plain = self.cloud_provider.with_context(active_test=False).model_ids.filtered(lambda m: m.code.startswith("plain-"))
        self.assertEqual((len(plain), len(plain.filtered("active"))), (11, 0))
        self.assertIn("Activate the ones you want to offer", action["params"]["message"])

    def test_connection_test(self):
        action = self.provider.with_user(self.user_admin).action_test_connection()
        self.assertEqual(action["params"]["type"], "success")
        self.assertEqual(self.provider.state, "ok")
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_admin.id)], limit=1)
        self.assertEqual(usage.feature, "test")

    def test_data_flow(self):
        data = self.env["ai.kit.provider"].with_user(self.user_ai).get_data_flow()
        chat = next(row for row in data["features"] if row["feature"] == "chat")
        self.assertEqual((chat["provider"], chat["is_local"]), ("Mock Provider", True))
        cloud = next(row for row in data["providers"] if row["id"] == self.cloud_provider.id)
        self.assertEqual((cloud["host"], cloud["is_local"]), ("api.openai.com", False))
        self.assertNotIn("sk-shared-secret", str(data))
