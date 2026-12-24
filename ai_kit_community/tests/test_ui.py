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

from odoo.tests import HttpCase, tagged
from odoo.tools import html2plaintext

from .common import AiKitCommon


@tagged("post_install", "-at_install")
class TestUi(AiKitCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_admin.password = "ai_admin_password"
        cls.provider.mock_reply = "Here is a **short** summary."

    def test_unit_tests(self):
        self.browser_js(
            "/web/tests?headless&loglevel=2&preset=desktop&timeout=15000&filter=@ai_kit_community",
            "", "", login="ai_admin", timeout=600, success_signal="[HOOT] Test suite succeeded",
        )

    def test_assistant_tour(self):
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_assistant_tour", login="ai_admin",
        )
        conversation = self.env["ai.kit.conversation"].search([("user_id", "=", self.user_admin.id)])
        self.assertEqual(len(conversation), 1)
        self.assertEqual(conversation.message_ids[0].res_id, self.partner.id)
        note = self.partner.message_ids[0]
        self.assertIn("<strong>short</strong>", note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))

    def test_approval_tour(self):
        self.partner.function = "Buyer"
        self.provider.mock_reply = json.dumps([
            {"text": "I will update the contact.", "tool_calls": [{"name": "update_record", "arguments": {
                "model": "res.partner", "ids": [self.partner.id], "values": {"function": "Director"},
            }}]},
            "The contact is now a director.",
        ])
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_approval_tour", login="ai_admin",
        )
        call = self.env["ai.kit.tool.call"].search([("user_id", "=", self.user_admin.id)])
        self.assertEqual((call.state, call.approver_id), ("undone", self.user_admin))
        self.assertEqual(self.partner.function, "Buyer")
        events = self.env["ai.kit.audit.entry"].search([("call_ref", "=", call.id)], order="id").mapped("event")
        self.assertEqual(events, ["proposed", "executed", "undone"])

    def test_search_tour(self):
        self.partner.country_id = self.env.ref("base.be")
        self.env["res.partner"].create({"name": "Second Search Partner"})
        self.provider.mock_reply = json.dumps({
            "domain": [["name", "ilike", "context"]], "group_by": ["country_id"], "label": "Context contacts",
        })
        self.start_tour(
            "/odoo/action-base.action_partner_form?view_type=list",
            "ai_kit_community_search_tour", login="ai_admin",
        )
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_admin.id)], limit=1)
        self.assertEqual((usage.feature, usage.res_model), ("search", "res.partner"))

    def test_smart_field_tour(self):
        smart = self.env["ai.kit.smart.field"].create({
            "name": "Job position",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "field_id": self.env["ir.model.fields"]._get("res.partner", "function").id,
            "prompt": "Guess the job position.",
            "view_id": self.env.ref("base.view_partner_form").id,
        })
        self.provider.mock_reply = json.dumps({"function": "Buyer"})
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_smart_field_tour", login="ai_admin",
        )
        self.assertEqual(self.partner.function, "Buyer")
        value = smart.value_ids
        self.assertEqual((value.state, value.is_locked, value.generated_by_id), ("filled", True, self.user_admin))

    def test_knowledge_tour(self):
        cited = self.env["res.partner"].create({
            "name": "Returns contact", "ref": "KNOWLEDGE-TOUR",
            "comment": "<p>Customers may return any product within thirty days of delivery.</p>",
        })
        collection = self.env["ai.kit.collection"].create({"name": "Handbook"})
        source = self.env["ai.kit.source"].create({
            "name": "Policies", "collection_id": collection.id, "kind": "records",
            "model_id": self.env["ir.model"]._get_id("res.partner"), "domain": "[('ref', '=', 'KNOWLEDGE-TOUR')]",
        })
        source.action_index()
        self.provider.mock_reply = "Customers have thirty days [1]."
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_knowledge_tour", login="ai_admin",
        )
        conversation = self.env["ai.kit.conversation"].search([("user_id", "=", self.user_admin.id)])
        self.assertEqual(conversation.collection_ids, collection)
        answer = conversation.message_ids[-1]
        self.assertEqual((answer.citations[0]["res_model"], answer.citations[0]["res_id"]), ("res.partner", cited.id))

    def test_extraction_tour(self):
        self.provider.mock_reply = json.dumps({"fields": {
            "name": {"value": "Jane Reader", "confidence": 0.97},
            "function": {"value": "Purchasing Director", "confidence": 0.5},
            "company_name": {"value": "Northwind Trading", "confidence": 0.9},
            "email": {"value": "jane.reader@northwind.example", "confidence": 0.99},
            "city": {"value": "Brussels", "confidence": 0.9},
        }})
        self.start_tour(
            "/odoo/action-ai_kit_community.ai_kit_extraction_action_upload",
            "ai_kit_community_extraction_tour", login="ai_admin",
        )
        extraction = self.env["ai.kit.extraction"].search([("user_id", "=", self.user_admin.id)])
        self.assertEqual(extraction.state, "done")
        partner = self.env["res.partner"].browse(extraction.res_id)
        self.assertEqual((partner.name, partner.function, partner.city), ("Jane Reader", "Head of Purchasing", "Brussels"))
        self.assertEqual(partner.create_uid, self.user_admin)

    def test_quick_action_tour(self):
        self.provider.mock_reply = "No duplicate found."
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_quick_action_tour", login="ai_admin",
        )
        question = self.env["ai.kit.message"].search([("user_id", "=", self.user_admin.id), ("role", "=", "user")])
        self.assertEqual((question.res_model, question.res_id), ("res.partner", self.partner.id))

    def test_writing_tour(self):
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.partner.id}",
            "ai_kit_community_writing_tour", login="ai_admin",
        )
        self.assertIn("<strong>short</strong>", self.partner.comment)
        self.assertNotIn("/", html2plaintext(self.partner.comment), "The powerbox trigger is not left behind")
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_admin.id)], limit=1)
        self.assertEqual((usage.feature, usage.res_model, usage.res_id), ("writing", "res.partner", self.partner.id))

    def test_assistant_builder_tour(self):
        self.provider.mock_reply = "You can return a product within thirty days."
        action = self.env.ref("ai_kit_community.ai_kit_assistant_action")
        self.start_tour(f"/odoo/action-{action.id}", "ai_kit_community_assistant_builder_tour", login="ai_admin")
        assistant = self.env["ai.kit.assistant"].search([("name", "=", "Returns Desk")])
        self.assertEqual((assistant.state, assistant.version), ("published", 1))
        self.assertEqual(assistant.scenario_ids.state, "passed")
        conversation = self.env["ai.kit.conversation"].search([
            ("user_id", "=", self.user_admin.id), ("origin", "=", "panel"),
        ])
        self.assertEqual(conversation.assistant_id, assistant)

    def test_public_bot_tour(self):
        collection = self.env["ai.kit.collection"].create({"name": "Shop FAQ"})
        self.env["ai.kit.source"].create({
            "name": "Hours", "collection_id": collection.id, "kind": "text",
            "text": "Opening hours. The shop is open Monday to Friday from nine to five.",
        }).action_index()
        bot = self.env["ai.kit.bot"].create({
            "name": "Shop Bot", "collection_ids": [(6, 0, collection.ids)], "user_id": self.user_admin.id,
            "operator_ids": [(6, 0, self.user_admin.ids)],
        })
        bot.action_publish()
        self.provider.mock_reply = "We are open Monday to Friday [1]."
        self.start_tour("/web/login", "ai_kit_community_public_bot_tour", login=None)
        session = self.env["ai.kit.bot.session"].search([("bot_id", "=", bot.id)])
        self.assertEqual((session.state, session.visitor_name), ("human", "Ada"))
        self.assertEqual(session.message_ids.mapped("role"), ["visitor", "bot", "system"])
        self.assertIn(self.user_admin.partner_id, session.channel_id.channel_member_ids.partner_id)

    def test_dashboard_tour(self):
        self.env["ai.kit.usage"].create({
            "user_id": self.user_admin.id, "company_id": self.company.id, "feature": "chat", "status": "ok",
            "model_id": self.model.id,
        })
        self.start_tour(
            "/odoo/action-ai_kit_community.ai_kit_dashboard_action", "ai_kit_community_dashboard_tour",
            login="ai_admin",
        )

    def test_preferences_action_for_regular_user(self):
        action = self.env.ref("ai_kit_community.ai_kit_user_setting_action_mine")
        result = action.with_user(self.user_ai).with_context(
            active_model="ai.kit.user.setting", active_id=False,
        ).run()
        setting = self.env["ai.kit.user.setting"].search([("user_id", "=", self.user_ai.id)])
        self.assertEqual(result["res_id"], setting.id)

    def test_menus_by_group(self):
        Menu = self.env["ir.ui.menu"]
        config = self.env.ref("ai_kit_community.ai_kit_community_menu_config")
        budgets = self.env.ref("ai_kit_community.ai_kit_budget_menu")
        root = self.env.ref("ai_kit_community.ai_kit_community_menu_root")
        visible = lambda user: Menu.with_user(user)._visible_menu_ids()  # noqa: E731
        self.assertNotIn(root.id, visible(self.user_plain))
        self.assertIn(root.id, visible(self.user_ai))
        self.assertNotIn(config.id, visible(self.user_ai))
        self.assertNotIn(budgets.id, visible(self.user_ai))
        self.assertIn(budgets.id, visible(self.user_manager))
        self.assertNotIn(config.id, visible(self.user_manager))
        self.assertIn(config.id, visible(self.user_admin))
