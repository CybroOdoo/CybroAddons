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

from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tests import tagged

from odoo.addons.ai_kit_community.tools import chat_runner
from odoo.addons.ai_kit_community.tools.adapters import ChatResult

from .common import AiKitCommon

# (answer of the model, accepted as is?)
GOLDEN = [
    ({"domain": [["is_company", "=", True]], "group_by": [], "label": "Companies"}, True),
    ({"domain": ["|", ["city", "ilike", "paris"], ["email", "ilike", "@example.com"]], "label": "Paris or example"}, True),
    ({"domain": [["create_date", ">=", "2026-01-01"], ["parent_id.name", "ilike", "azure"]], "group_by": ["create_date:month", "country_id"]}, True),
    ({"domain": [["category_id", "in", [1, 2]], "!", ["active", "=", False]]}, True),
    ({"domain": []}, True),
    ({"domain": [["shoe_size", ">", 40]]}, False),
    ({"domain": [["name", "resembles", "x"]]}, False),
    ({"domain": [["name", "="]]}, False),
    ({"domain": "name = x"}, False),
    ({"domain": ["^", ["name", "=", "x"]]}, False),
    ({"domain": [], "group_by": ["create_date:fortnight"]}, False),
    ({"domain": [["password", "!=", False]]}, False),
]
REPAIRED = {"domain": [["name", "ilike", "context"]], "label": "Context"}


@tagged("post_install", "-at_install")
class TestNlSearch(AiKitCommon):

    def search(self, answers, question="show me things", user=None, model="res.partner"):
        results = [ChatResult(text=answer if isinstance(answer, str) else json.dumps(answer)) for answer in answers]
        self.company.ai_kit_chat_model_id = self.cloud_model
        with patch.object(chat_runner, "complete", side_effect=results) as complete:
            result = self.env["ai.kit.engine"].with_user(user or self.user_ai).nl_search(model, question)
        return result, complete

    def test_golden_set(self):
        Partner = self.env["res.partner"]
        for answer, valid in GOLDEN:
            with self.subTest(answer=answer):
                result, complete = self.search([answer, REPAIRED])
                self.assertEqual(complete.call_count, 1 if valid else 2, "Invalid searches are sent back for repair")
                Domain(result["domain"]).validate(Partner)
                self.assertEqual(result["count"], Partner.with_user(self.user_ai).search_count(result["domain"]))
                if not valid:
                    self.assertEqual(result["domain"], REPAIRED["domain"])

    def test_repair_message_explains_the_problem(self):
        _result, complete = self.search([{"domain": [["shoe_size", ">", 40]]}, REPAIRED])
        retry_messages = complete.call_args_list[1].args[1]
        self.assertIn("shoe_size", retry_messages[-1]["content"])
        self.assertEqual(retry_messages[-2]["role"], "assistant")

    def test_tolerates_fences_and_chatter(self):
        result, _complete = self.search(['Sure!\n```json\n{"domain": [["name", "ilike", "context"]], "label": "Ctx"}\n```'])
        self.assertEqual((result["label"], result["count"]), ("Ctx", 1))

    def test_gives_up_after_one_repair(self):
        # Not assertRaises: it would roll back the usage rows this test reads.
        try:
            self.search(["not json", "still not json"])
        except UserError as error:
            self.assertIn("usable answer", str(error))
        else:
            self.fail("An unusable answer must be reported")
        usage = self.env["ai.kit.usage"].search([("feature", "=", "search")])
        self.assertEqual(len(usage), 2, "Both attempts are metered")

    def test_prompt_only_lists_fields_the_user_may_use(self):
        self.env["ai.kit.data.rule"].create({
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "field_ids": [(6, 0, self.env["ir.model.fields"]._get("res.partner", "email").ids)],
        })
        _result, complete = self.search([REPAIRED])
        prompt = complete.call_args.args[1][-1]["content"]
        self.assertIn("- name (char)", prompt)
        self.assertNotIn("- email (char)", prompt)
        result, complete = self.search([{"domain": [["email", "ilike", "x"]]}, REPAIRED])
        self.assertEqual(complete.call_count, 2)

    def test_model_choices_start_on_the_configured_model(self):
        """The picker offers every usable chat model and starts on the configured one."""
        Engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        self.company.ai_kit_chat_model_id = self.cloud_model
        choices = Engine.get_model_choices("search")
        self.assertEqual(choices["default_model_id"], self.cloud_model.id)
        self.assertIn(self.model.id, [model["id"] for model in choices["models"]])
        self.company.ai_kit_extraction_model_id = self.model
        self.assertEqual(Engine.get_model_choices("extraction")["default_model_id"], self.model.id)
        with self.assertRaises(UserError):
            Engine.get_model_choices("chat")

    def test_chosen_model_is_used_and_checked(self):
        result = [ChatResult(text=json.dumps(REPAIRED))]
        self.company.ai_kit_chat_model_id = self.cloud_model
        Engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        with patch.object(chat_runner, "complete", side_effect=result * 3) as complete:
            Engine.nl_search("res.partner", "show me things", model_id=self.model.id)
            self.assertEqual(complete.call_args.args[0].model_id, self.model.id)
            # A model that is gone or switched off gives way to the configured one.
            Engine.nl_search("res.partner", "show me things", model_id=10**9)
            self.assertEqual(complete.call_args.args[0].model_id, self.cloud_model.id)
            self.model.active = False
            Engine.nl_search("res.partner", "show me things", model_id=self.model.id)
            self.assertEqual(complete.call_args.args[0].model_id, self.cloud_model.id)

    def test_access(self):
        with self.assertRaises(AccessError):
            self.search([REPAIRED], user=self.user_plain)
        with self.assertRaises(UserError):
            self.search([REPAIRED], model="ir.model.access")
        with self.assertRaises(UserError):
            self.search([REPAIRED], question="   ")
