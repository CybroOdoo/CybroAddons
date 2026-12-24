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
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged

from odoo.addons.ai_kit_community.models.ai_kit_toolbox import TOOL_DEFS

from .common import AiKitMediaCommon

PACK_TOOLS = {"stalled_deals": "crm.lead", "accounting_summary": "account.move", "check_bill": "account.move"}


@tagged("post_install", "-at_install")
class TestPacks(AiKitMediaCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_ai.group_ids += cls.env.ref("base.group_partner_manager")
        cls.toolbox = cls.env["ai.kit.toolbox"].with_user(cls.user_ai)

    def tool_names(self):
        return {spec["name"] for spec in self.toolbox._get_tool_specs()}

    # -- availability --------------------------------------------------

    def test_pack_tools_exist_only_with_their_app(self):
        names = self.tool_names()
        for key, model in PACK_TOOLS.items():
            self.assertEqual(TOOL_DEFS[key]["requires"], model)
            self.assertEqual(key in names, model in self.env, f"{key} is offered exactly when {model} is installed")
        self.assertIn("find_duplicates", names)
        self.assertTrue(
            self.env["ai.kit.tool"].search([("key", "in", list(PACK_TOOLS))]),
            "The tool records exist either way, so an administrator can set their policy",
        )

    def test_pack_tool_called_without_its_app_is_refused(self):
        missing = [key for key, model in PACK_TOOLS.items() if model not in self.env]
        if not missing:
            self.skipTest("Every pack app is installed")
        self.provider.mock_reply = json.dumps([
            {"tool_calls": [{"name": missing[0], "arguments": {"id": 1, "date_from": "2026-01-01", "date_to": "2026-01-31"}}]},
            "That is not available here.",
        ])
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Check it")
        call = conversation.message_ids[-1].tool_call_ids
        self.assertEqual(call.state, "failed")
        self.assertIn("Unknown tool", call.result)

    def test_quick_actions_follow_installed_apps_and_groups(self):
        Action = self.env["ai.kit.quick.action"]
        offered = Action.with_user(self.user_ai).get_for_model("res.partner")
        self.assertEqual([row["name"] for row in offered], ["Find duplicates"])
        keys = set(Action.search([("key", "!=", False)]).mapped("key"))
        self.assertEqual("lead_summary" in keys, "crm.lead" in self.env)
        self.assertEqual("bill_check" in keys, "account.move" in self.env)
        self.assertEqual("lead_draft_quote" in keys, "crm.lead" in self.env and "sale.order" in self.env)
        Action.search([("key", "=", "partner_duplicates")]).group_ids = self.env.ref(
            "ai_kit_community.ai_kit_community_group_manager",
        )
        self.assertEqual(Action.with_user(self.user_ai).get_for_model("res.partner"), [])
        self.assertTrue(Action.with_user(self.user_manager).get_for_model("res.partner"))
        self.assertEqual(Action.with_user(self.user_ai).get_for_model("no.such.model"), [])
        custom = Action.create({
            "name": "Summarise", "prompt": "Summarise this contact.",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
        })
        self.assertIn(custom.id, [row["id"] for row in Action.with_user(self.user_ai).get_for_model("res.partner")])

    def test_configuration_lists_bring_late_defaults(self):
        Action = self.env["ai.kit.quick.action"]
        Template = self.env["ai.kit.extract.template"]
        Action.search([("key", "=", "partner_duplicates")]).unlink()
        Template.search([("key", "=", "contact_card")]).unlink()
        opened = self.env.ref("ai_kit_community.ai_kit_quick_action_action_open").with_user(self.user_admin).run()
        self.assertEqual(opened["res_model"], "ai.kit.quick.action")
        self.assertTrue(Action.search([("key", "=", "partner_duplicates")]))
        opened = self.env.ref("ai_kit_community.ai_kit_extract_template_action_open").with_user(self.user_admin).run()
        self.assertEqual(opened["res_model"], "ai.kit.extract.template")
        self.assertTrue(Template.search([("key", "=", "contact_card")]))
        with self.assertRaises(AccessError):
            Action.with_user(self.user_ai).action_open_list()

    # -- duplicates ----------------------------------------------------

    def test_find_duplicates(self):
        Partner = self.env["res.partner"]
        twin = Partner.create({"name": "Context Twin", "email": "CONTEXT@example.com"})
        namesake = Partner.create({"name": "context partner"})
        Partner.create({"name": "Unrelated", "email": "else@example.com"})
        ok, outcome = self.toolbox._execute("find_duplicates", {"model": "res.partner", "id": self.partner.id})
        self.assertTrue(ok)
        result = json.loads(outcome["result"])
        found = {row["id"]: row["reasons"] for row in result["duplicates"]}
        self.assertEqual(set(found), {twin.id, namesake.id})
        self.assertEqual(found[twin.id], ["same e-mail address"])
        self.assertEqual(found[namesake.id], ["same name"])
        self.assertEqual(self.partner.exists() | twin.exists(), self.partner | twin, "Nothing is merged or deleted")

    def test_duplicates_respect_data_rules(self):
        self.env["res.partner"].create({"name": "Context Twin", "email": "context@example.com"})
        self.env["ai.kit.data.rule"].create({
            "model_id": self.env["ir.model"]._get_id("res.partner"), "mode": "never",
            "field_ids": [(6, 0, self.env["ir.model.fields"]._get("res.partner", "email").ids)],
        })
        _ok, outcome = self.toolbox._execute("find_duplicates", {"model": "res.partner", "id": self.partner.id})
        self.assertEqual(json.loads(outcome["result"])["duplicates"], [], "An excluded field is not used to match")

    # -- marker --------------------------------------------------------

    def test_assistant_posts_are_marked_as_ai(self):
        ok, _outcome = self.toolbox._execute("log_note", {"model": "res.partner", "id": self.partner.id, "body": "Call back"})
        self.assertTrue(ok)
        self.assertIn("Written with AI Kit", self.partner.message_ids[0].body)
        self.company.ai_kit_mark_generated = False
        self.toolbox._execute("log_note", {"model": "res.partner", "id": self.partner.id, "body": "Second note"})
        self.assertNotIn("Written with AI Kit", self.partner.message_ids[0].body)

    # -- digests -------------------------------------------------------

    def digest(self, **values):
        return self.env["ai.kit.digest"].create({
            "name": "Contacts to review", "kind": "records",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "domain": "[('ref', '=', 'DIGEST')]", "user_ids": [(6, 0, self.user_ai.ids)], **values,
        })

    def test_digest_is_written_from_the_recipients_own_data(self):
        other_company = self.env["res.company"].create({"name": "Other Digest Company"})
        Partner = self.env["res.partner"]
        visible = Partner.create({"name": "Digest Visible", "ref": "DIGEST"})
        Partner.create({"name": "Digest Hidden", "ref": "DIGEST", "company_id": other_company.id})
        self.provider.mock_reply = "One contact needs a review."
        digest = self.digest()
        captured = {}
        engine = type(self.env["ai.kit.engine"])
        original = engine._generate

        def spy(self, feature, messages, **kwargs):
            captured.update(feature=feature, uid=self.env.uid, request=messages[-1]["content"])
            return original(self, feature, messages, **kwargs)

        with patch.object(engine, "_generate", spy):
            digest.action_send_now()
        self.assertEqual((captured["feature"], captured["uid"]), ("digest", self.user_ai.id))
        self.assertIn("Digest Visible", captured["request"])
        self.assertNotIn("Digest Hidden", captured["request"], "The model only sees what the recipient may read")
        mail = self.env["mail.mail"].search([("subject", "=", "Contacts to review")])
        self.assertEqual(len(mail), 1)
        self.assertIn(self.user_ai.email, mail.email_to)
        self.assertIn("One contact needs a review.", mail.body_html)
        self.assertIn(f"/mail/view?model=res.partner&amp;res_id={visible.id}", mail.body_html)
        self.assertNotIn("Digest Hidden", mail.body_html)
        self.assertIn("/ai_kit_community/digest/unsubscribe/", mail.body_html)
        self.assertIn("Written with AI Kit", mail.body_html)
        self.assertEqual(digest.last_message, "1 digests sent")
        usage = self.env["ai.kit.usage"].search([("feature", "=", "digest")])
        self.assertEqual(usage.user_id, self.user_ai, "The digest is metered on its recipient")

    def test_nothing_to_report_sends_nothing(self):
        digest = self.digest()
        digest.action_send_now()
        self.assertFalse(self.env["mail.mail"].search([("subject", "=", "Contacts to review")]))
        self.assertFalse(self.env["ai.kit.usage"].search([("feature", "=", "digest")]), "No model call either")
        self.assertEqual(digest.last_message, "0 digests sent")

    def test_digest_as_discuss_notification(self):
        self.env["res.partner"].create({"name": "Digest Visible", "ref": "DIGEST"})
        self.digest(channel="inbox").action_send_now()
        message = self.env["mail.message"].search([("subject", "=", "Contacts to review")])
        self.assertEqual(message.notified_partner_ids, self.user_ai.partner_id)
        self.assertFalse(self.env["mail.mail"].search([("subject", "=", "Contacts to review"), ("email_to", "!=", False)]))

    def test_scheduled_digests_move_to_the_next_period(self):
        self.env["res.partner"].create({"name": "Digest Visible", "ref": "DIGEST"})
        now = fields.Datetime.now()
        due = self.digest(next_run=now - timedelta(days=9), interval="weekly")
        later = self.digest(name="Not due", next_run=now + timedelta(days=2))
        with patch.object(type(self.env["ir.cron"]), "_commit_progress", return_value=1.0):
            self.env["ai.kit.digest"]._cron_send()
        self.assertTrue(due.last_run)
        self.assertGreater(due.next_run, now)
        self.assertLessEqual(due.next_run, now + timedelta(days=7))
        self.assertFalse(later.last_run)

    def test_budget_stops_digests(self):
        self.env["res.partner"].create({"name": "Digest Visible", "ref": "DIGEST"})
        self.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", True)
        digest = self.digest(user_ids=[(6, 0, (self.user_ai | self.user_manager).ids)])
        digest.action_send_now()
        self.assertIn("turned off", digest.last_message)
        self.assertFalse(self.env["mail.mail"].search([("subject", "=", "Contacts to review")]))

    def test_digest_definition_is_checked(self):
        with self.assertRaises(ValidationError):
            self.digest(domain="[('no_such_field', '=', 1)]")
        with self.assertRaises(ValidationError):
            self.env["ai.kit.digest"].create({"name": "No model", "kind": "records"})
        with self.assertRaises(AccessError):
            self.digest().with_user(self.user_ai).name = "Renamed"

    def test_unsubscribe_link(self):
        digest = self.digest(user_ids=[(6, 0, (self.user_ai | self.user_manager).ids)])
        base = f"/ai_kit_community/digest/unsubscribe/{digest.id}/{self.user_ai.id}"
        token = digest._token(self.user_ai)
        self.authenticate(None, None)
        self.assertEqual(self.url_open(f"{base}/wrong-token").status_code, 404)
        other_token = digest._token(self.user_manager)
        self.assertEqual(self.url_open(f"{base}/{other_token}").status_code, 404, "A token is tied to one recipient")
        page = self.url_open(f"{base}/{token}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Stop receiving this digest?", page.text)
        self.assertIn(self.user_ai, digest.user_ids, "Opening the link changes nothing: mail scanners open links too")
        done = self.url_open(f"{base}/{token}", data={"csrf_token": self.csrf_token()})
        self.assertIn("no longer receive", done.text)
        digest.invalidate_recordset()
        self.assertEqual(digest.user_ids, self.user_manager)

    # -- CRM -----------------------------------------------------------

    def test_stalled_deals(self):
        if "crm.lead" not in self.env:
            self.skipTest("CRM is not installed")
        self.user_ai.group_ids += self.env.ref("sales_team.group_sale_salesman_all_leads")
        Lead = self.env["crm.lead"]
        old = fields.Datetime.now() - timedelta(days=30)
        stalled = Lead.create({"name": "Stalled deal", "type": "opportunity", "expected_revenue": 5000, "user_id": self.user_ai.id})
        planned = Lead.create({"name": "Planned deal", "type": "opportunity", "expected_revenue": 900})
        fresh = Lead.create({"name": "Fresh deal", "type": "opportunity", "expected_revenue": 700})
        self.env.flush_all()
        self.env.cr.execute("UPDATE crm_lead SET write_date = %s WHERE id IN %s", (old, tuple((stalled | planned).ids)))
        self.env.invalidate_all()
        planned.activity_schedule("mail.mail_activity_data_todo", summary="Call")
        self.env.flush_all()
        self.env.cr.execute("UPDATE crm_lead SET write_date = %s WHERE id = %s", (old, planned.id))
        self.env.invalidate_all()
        ok, outcome = self.toolbox._execute("stalled_deals", {"days": 14})
        self.assertTrue(ok, outcome)
        result = json.loads(outcome["result"])
        names = [deal["name"] for deal in result["deals"]]
        self.assertIn("Stalled deal", names)
        self.assertNotIn("Planned deal", names, "A deal with a planned activity is not stalled")
        self.assertNotIn(fresh.name, names)
        self.assertGreaterEqual(result["expected_revenue_at_stake"], 5000)
        self.assertIn("stalled_deals", self.tool_names())
        digest = self.env["ai.kit.digest"].create({
            "name": "Pipeline check", "kind": "stalled_deals", "user_ids": [(6, 0, self.user_ai.ids)],
        })
        digest.action_send_now()
        mail = self.env["mail.mail"].search([("subject", "=", "Pipeline check")])
        self.assertIn(f"res_id={stalled.id}", mail.body_html)

    # -- accounting ----------------------------------------------------

    def test_accounting_figures_and_bill_check(self):
        if "account.move" not in self.env:
            self.skipTest("Invoicing is not installed")
        self.user_ai.group_ids += self.env.ref("account.group_account_invoice")
        Move = self.env["account.move"]
        vendor = self.env["res.partner"].create({"name": "Regular Vendor"})
        customer = self.env["res.partner"].create({"name": "Good Customer"})
        today = fields.Date.context_today(self.env.user)

        def move(move_type, partner, amount, ref=None, post=True, date=None):
            record = Move.create({
                "move_type": move_type, "partner_id": partner.id, "ref": ref,
                "invoice_date": date or today, "invoice_date_due": date or today,
                "invoice_line_ids": [(0, 0, {"name": "Item", "quantity": 1, "price_unit": amount, "tax_ids": False})],
            })
            if post:
                record.action_post()
            return record

        invoice = move("out_invoice", customer, 1000, date=today - timedelta(days=40))
        for index in range(4):
            move("in_invoice", vendor, 100 + index, ref=f"REG-{index}")
        ok, outcome = self.toolbox._execute("accounting_summary", {
            "date_from": str(today - timedelta(days=60)), "date_to": str(today),
        })
        self.assertTrue(ok, outcome)
        figures = json.loads(outcome["result"])
        self.assertGreaterEqual(figures["invoiced_untaxed"]["amount"], 1000)
        self.assertGreaterEqual(figures["billed_by_vendors_untaxed"]["amount"], 406)
        self.assertGreaterEqual(figures["customers_overdue_now"]["count"], 1)
        self.assertIn("Good Customer", [row["customer"] for row in figures["best_customers"]])
        ok, outcome = self.toolbox._execute("accounting_summary", {"date_from": "soon", "date_to": "later"})
        self.assertFalse(ok)

        suspicious = move("in_invoice", vendor, 5000, ref="REG-1", post=False)
        ok, outcome = self.toolbox._execute("check_bill", {"id": suspicious.id})
        self.assertTrue(ok, outcome)
        check = json.loads(outcome["result"])
        warnings = " ".join(check["warnings"])
        self.assertIn("Possible duplicate", warnings)
        self.assertIn("far above this vendor's usual bills", warnings)
        self.assertTrue(check["usual_accounts"])
        ok, outcome = self.toolbox._execute("check_bill", {"id": invoice.id})
        self.assertFalse(ok)
        self.assertIn("not a vendor bill", outcome["result"])

        overdue = self.env["ai.kit.pack"].with_user(self.user_ai)._overdue_invoices()
        self.assertIn(invoice.id, [row["id"] for row in overdue["invoices"]])
