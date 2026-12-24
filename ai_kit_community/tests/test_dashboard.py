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
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import AiKitCommon


@tagged("post_install", "-at_install")
class TestDashboard(AiKitCommon):

    def dashboard(self, user, period="30"):
        return self.env["ai.kit.dashboard"].with_user(user).get_dashboard(period)

    def spend(self, user, cost=0.0, days_ago=0, **values):
        usage = self.env["ai.kit.usage"].create({
            "user_id": user.id, "company_id": self.company.id, "feature": "chat", "status": "ok",
            "cost": cost, "currency_id": self.usd.id, "model_id": self.model.id, "duration_ms": 2000,
            **values,
        })
        if days_ago:
            usage.flush_recordset()
            self.env.cr.execute(
                "UPDATE ai_kit_usage SET create_date = %s WHERE id = %s",
                [fields.Datetime.now() - timedelta(days=days_ago), usage.id],
            )
            usage.invalidate_recordset()
        return usage

    def test_a_user_sees_only_what_concerns_them(self):
        self.spend(self.user_ai, 1.5)
        self.spend(self.user_ai, 0.5, feature="writing")
        self.spend(self.user_ai, 4.0, days_ago=40)
        self.spend(self.user_other, 9.0)
        conversation = self.env["ai.kit.conversation"].create({"user_id": self.user_ai.id, "name": "Stock question"})
        message = self.env["ai.kit.message"].create({"conversation_id": conversation.id, "role": "assistant"})
        self.env["ai.kit.tool.call"].create([
            {"name": "Update record", "message_id": message.id, "risk": "write", "state": "pending"},
            {"name": "Create record", "message_id": message.id, "risk": "write", "state": "done"},
        ])
        self.env["ai.kit.extract.template"]._ensure_defaults()
        template = self.env["ai.kit.extract.template"].search([("key", "=", "contact_card")])
        self.env["ai.kit.extraction"].create([
            {"name": "Card A", "template_id": template.id, "user_id": self.user_ai.id, "state": "extracted"},
            {"name": "Card B", "template_id": template.id, "user_id": self.user_other.id, "state": "extracted"},
        ])
        data = self.dashboard(self.user_ai)
        self.assertFalse(data["team"])
        self.assertFalse(data["setup"])
        mine = data["mine"]
        self.assertEqual((mine["approvals"], mine["reviews"], mine["requests"]), (1, 1, 2))
        self.assertIn("2.00", mine["cost"])
        self.assertEqual([row["name"] for row in mine["conversations"]], ["Stock question"])
        self.assertFalse(mine["budget"])
        # The lists behind the figures are filtered on the user as well.
        Call = self.env["ai.kit.tool.call"].with_user(self.user_ai)
        self.assertEqual(Call.search_count(mine["approvals_link"]["domain"]), 1)
        self.assertEqual(self.dashboard(self.user_other)["mine"]["requests"], 1)

    def test_the_period_limits_what_is_counted(self):
        self.spend(self.user_ai, days_ago=10)
        self.spend(self.user_ai)
        self.assertEqual(self.dashboard(self.user_ai, "7")["mine"]["requests"], 1)
        self.assertEqual(self.dashboard(self.user_ai, "30")["mine"]["requests"], 2)
        with self.assertRaises(UserError):
            self.dashboard(self.user_ai, "year")

    def test_a_user_learns_how_full_their_budget_is_but_not_the_amounts(self):
        self.env["ai.kit.budget"].create({"name": "Company cap", "amount": 10.0, "warning_percent": 80})
        self.spend(self.user_other, 8.5)
        budget = self.dashboard(self.user_ai)["mine"]["budget"]
        self.assertEqual(budget, {"name": "Company cap", "percent": 85.0, "state": "warning"})

    def test_a_manager_sees_the_company_figures(self):
        # A database that was already used must not influence the averages.
        self.env["ai.kit.usage"].search([("company_id", "=", self.company.id)]).unlink()
        before = self.dashboard(self.user_manager)["team"]
        self.assertEqual((before["requests"], before["chart"]["datasets"]), (0, []))
        self.spend(self.user_ai, 1.0)
        self.spend(self.user_ai, 1.0, is_local=True)
        self.spend(self.user_other, 2.0, feature="writing")
        self.spend(self.user_other, status="error")
        self.spend(self.user_other, 5.0, days_ago=45)
        self.env["ai.kit.budget"].create({"name": "Company cap", "amount": 10.0})
        team = self.dashboard(self.user_manager)["team"]
        self.assertEqual(team["requests"] - before["requests"], 4)
        self.assertEqual(team["users"] - before["users"], 2)
        self.assertGreater(team["failure_percent"], 0)
        self.assertGreater(team["local_percent"], 0)
        self.assertEqual(team["seconds"], 2.0)
        chart = team["chart"]
        self.assertEqual(len(chart["labels"]), 30)
        self.assertEqual(
            sum(sum(dataset["data"]) for dataset in chart["datasets"])
            - sum(sum(dataset["data"]) for dataset in before["chart"]["datasets"]),
            4,
        )
        self.assertEqual({"Assistant", "Writing Tools"} - {dataset["label"] for dataset in chart["datasets"]}, set())
        self.assertIn(self.user_ai.name, [row["name"] for row in team["top_users"]])
        self.assertIn(self.model.display_name, [row["name"] for row in team["top_models"]])
        self.assertEqual(team["budgets"][0]["name"], "Company cap")
        self.assertGreater(team["budgets"][0]["percent"], 0)
        self.assertEqual(
            self.env["ai.kit.usage"].with_user(self.user_manager).search_count(team["failures_link"]["domain"]),
            self.env["ai.kit.usage"].search_count([
                ("company_id", "=", self.company.id), ("status", "=", "error"),
                ("create_date", ">=", fields.Datetime.now() - timedelta(days=28)),
            ]),
        )
        self.assertFalse(self.dashboard(self.user_manager)["setup"])

    def test_an_administrator_sees_what_needs_fixing(self):
        keys = lambda: {issue["key"] for issue in self.dashboard(self.user_admin)["setup"]["issues"]}  # noqa: E731
        self.assertFalse({"disabled", "provider_failed", "keys", "no_model"} & keys())
        self.cloud_provider.state = "error"
        self.env["ai.kit.mcp.key"].create({
            "name": "Old client", "user_id": self.user_admin.id, "company_id": self.company.id,
            "expiration_date": fields.Date.add(fields.Date.today(), days=3),
        })
        self.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", True)
        data = self.dashboard(self.user_admin)
        self.assertTrue(data["disabled"])
        self.assertTrue({"disabled", "provider_failed", "keys"} <= keys())
        failed = next(issue for issue in data["setup"]["issues"] if issue["key"] == "provider_failed")
        self.assertEqual(failed["detail"], "Cloud Provider")
        self.assertEqual(failed["link"]["domain"], [("id", "in", self.cloud_provider.ids)])

    def test_first_steps_disappear_once_done(self):
        self.env["ai.kit.usage"].search([("company_id", "=", self.company.id), ("feature", "=", "chat")]).unlink()
        steps = {step["key"]: step["done"] for step in self.dashboard(self.user_admin)["setup"]["first_run"]}
        self.assertEqual(steps, {"provider": True, "models": True, "default": True, "chat": False})
        self.spend(self.user_ai)
        self.assertFalse(self.dashboard(self.user_admin)["setup"]["first_run"])

    def test_people_outside_ai_kit_are_refused(self):
        portal = new_test_user(self.env, login="ai_dash_portal", groups="base.group_portal")
        for user in (self.user_plain, portal):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.dashboard(user)

    def test_the_app_opens_on_the_dashboard(self):
        root = self.env.ref("ai_kit_community.ai_kit_community_menu_root")
        first = root.child_id.sorted("sequence")[0]
        self.assertEqual(first.action, self.env.ref("ai_kit_community.ai_kit_dashboard_action"))
        self.assertIn(first.id, self.env["ir.ui.menu"].with_user(self.user_ai)._visible_menu_ids())
