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

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AiKitCommon


@tagged("post_install", "-at_install")
class TestSmartField(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider.mock_reply = json.dumps({"function": "Buyer"})
        cls.Fields = cls.env["ir.model.fields"]
        cls.smart = cls.env["ai.kit.smart.field"].create({
            "name": "Job position",
            "model_id": cls.env["ir.model"]._get_id("res.partner"),
            "field_id": cls.Fields._get("res.partner", "function").id,
            "prompt": "Guess the job position from the notes.",
            "user_id": cls.user_admin.id,
        })

    def process(self, batch_limit=5000):
        cron = type(self.env["ir.cron"])
        with patch.object(cron, "_commit_progress", lambda *args, **kwargs: float("inf")):
            self.env["ai.kit.job"]._cron_process(batch_limit=batch_limit)

    def state(self, partner=None):
        return self.smart.with_user(self.user_admin).get_state((partner or self.partner).id)

    def test_fill_on_demand(self):
        self.assertEqual(self.state()["state"], "empty")
        state = self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(self.partner.function, "Buyer")
        self.assertEqual((state["state"], state["is_locked"], state["can_write"]), ("filled", False, True))
        usage = self.env["ai.kit.usage"].search([("feature", "=", "smart_field")])
        self.assertEqual((usage.user_id, usage.res_id), (self.user_admin, self.partner.id))

    def test_needs_write_access(self):
        with self.assertRaises(AccessError):
            self.smart.with_user(self.user_ai).action_generate(self.partner.id)
        self.assertFalse(self.smart.with_user(self.user_ai).get_state(self.partner.id)["can_write"])
        with self.assertRaises(AccessError):
            self.smart.with_user(self.user_ai).set_lock(self.partner.id, True)
        self.assertFalse(self.partner.function)

    def test_values_are_coerced_and_repaired(self):
        self.smart.field_id = self.Fields._get("res.partner", "type")
        self.provider.mock_reply = '```json\n{"type": "Invoice"}\n```'
        self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(self.partner.type, "invoice", "A label is mapped to its option")
        self.provider.mock_reply = '{"type": "castle"}'
        state = self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(state["state"], "failed")
        self.assertIn("castle", state["error"])
        self.assertEqual(self.partner.type, "invoice")
        self.provider.mock_reply = '{"type": null}'
        self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(self.partner.type, "invoice", "An unknown value leaves the field alone")

    def test_many2one_by_name(self):
        self.smart.field_id = self.Fields._get("res.partner", "country_id")
        self.provider.mock_reply = '{"country_id": "Belgium"}'
        self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(self.partner.country_id, self.env.ref("base.be"))

    def test_lock_protects_from_automatic_fills(self):
        self.partner.function = "Hand written"
        self.smart.with_user(self.user_admin).set_lock(self.partner.id, True)
        self.assertEqual(self.smart.with_user(self.user_admin)._fill(self.partner), "locked")
        self.smart._mark_stale(self.partner)
        self.assertFalse(self.env["ai.kit.job"].search([]), "Locked values are not queued")
        self.smart.filter_domain = repr([("id", "=", self.partner.id)])
        self.smart.with_user(self.user_admin).action_fill_all()
        self.process()
        self.assertEqual(self.partner.function, "Hand written")
        self.assertTrue(self.state()["is_locked"])
        self.smart.with_user(self.user_admin).action_generate(self.partner.id)
        self.assertEqual(self.partner.function, "Buyer", "Asking explicitly overrides the lock")

    def test_change_marks_stale_and_refreshes_in_background(self):
        self.smart.write({
            "trigger": "on_change",
            "trigger_field_ids": [(6, 0, self.Fields._get("res.partner", "comment").ids)],
        })
        automation = self.smart.automation_id
        self.assertEqual(automation.action_server_ids.state, "ai_kit")
        self.partner.name = "Renamed"
        self.assertEqual(self.state()["state"], "empty", "Unwatched fields do not trigger")
        self.partner.comment = "<p>Head of purchasing</p>"
        self.assertEqual(self.state()["state"], "stale")
        self.assertFalse(self.partner.function, "The write itself does not wait for the model")
        job = self.env["ai.kit.job"].search([])
        self.assertEqual((job.state, job.pending_ids, job.user_id), ("queued", [self.partner.id], self.user_admin))
        self.process()
        self.assertEqual((self.partner.function, self.state()["state"], job.state), ("Buyer", "filled", "done"))
        self.assertEqual(len(self.env["ai.kit.job"].search([])), 1, "Filling does not trigger itself")
        self.smart.trigger = "manual"
        self.assertFalse(automation.exists())

    def test_definition_checks(self):
        with self.assertRaises(ValidationError):
            self.smart.write({"trigger": "on_change", "trigger_field_ids": [(5, 0, 0)]})
        with self.assertRaises(ValidationError):
            self.smart.write({
                "trigger": "on_change",
                "trigger_field_ids": [(6, 0, self.Fields._get("res.partner", "function").ids)],
            })
        with self.assertRaises(AccessError):
            self.smart.with_user(self.user_manager).write({"prompt": "x"})

    def test_badge_view_follows_the_definition(self):
        form = self.env.ref("base.view_partner_form")
        self.smart.view_id = form
        badge = self.smart.badge_view_id
        self.assertEqual(badge.inherit_id, form)
        arch = self.env["res.partner"].get_view(form.id, "form")["arch"]
        self.assertIn(f'<widget name="ai_kit_smart_field" smart_field="{self.smart.id}" field="function"', arch)
        self.smart.active = False
        self.assertFalse(badge.exists())
        self.assertNotIn("ai_kit_smart_field", self.env["res.partner"].get_view(form.id, "form")["arch"])

    def test_thousand_records_through_the_queue(self):
        """Acceptance: a smart field fills 1,000 records in the background."""
        partners = self.env["res.partner"].create([{"name": f"Bulk {index:04d}"} for index in range(1000)])
        self.smart.filter_domain = repr([("id", "in", partners.ids)])
        action = self.smart.with_user(self.user_admin).action_fill_all()
        job = self.env["ai.kit.job"].browse(action["res_id"])
        self.assertEqual((job.state, job.total, job.progress), ("queued", 1000, 0.0))
        self.assertFalse(any(partners.mapped("function")), "Queueing returns at once; nothing is filled yet")
        self.process(batch_limit=400)
        self.assertEqual((job.state, job.done_count, job.progress), ("running", 400, 40.0))
        job.action_pause()
        self.process()
        self.assertEqual(job.done_count, 400, "A paused job rests")
        job.action_resume()
        self.process()
        self.assertEqual((job.state, job.done_count, job.failed_count), ("done", 1000, 0))
        self.assertFalse(job.pending_ids)
        self.assertEqual(set(partners.mapped("function")), {"Buyer"})
        self.assertEqual(self.env["ai.kit.usage"].search_count([("feature", "=", "smart_field")]), 1000)

    def test_job_pauses_at_the_budget(self):
        partners = self.env["res.partner"].create([{"name": f"Budget {index}"} for index in range(5)])
        self.smart.filter_domain = repr([("id", "in", partners.ids)])
        # One unit per output token: each fill costs 6, so the budget of 15 allows three.
        self.model.write({"input_price": 0.0, "output_price": 1_000_000.0})
        self.env["ai.kit.budget"].create({"name": "Smart cap", "amount": 15.0, "feature": "smart_field"})
        action = self.smart.with_user(self.user_admin).action_fill_all()
        job = self.env["ai.kit.job"].browse(action["res_id"])
        self.process()
        self.assertEqual(job.state, "paused")
        self.assertIn("Smart cap", job.message)
        self.assertEqual(job.done_count, 3)
        self.assertEqual(len(job.pending_ids), 5 - job.done_count, "Nothing is lost: the rest waits")
        spent = sum(self.env["ai.kit.usage"].search([("feature", "=", "smart_field")]).mapped("cost"))
        self.assertEqual(spent, 18.0, "Spending stops with the request that reaches the limit")

    def test_job_survives_bad_records_and_cancel(self):
        partners = self.env["res.partner"].create([{"name": f"Mixed {index}"} for index in range(3)])
        self.smart.filter_domain = repr([("id", "in", partners.ids)])
        self.provider.mock_reply = "no json here"
        action = self.smart.with_user(self.user_admin).action_fill_all()
        job = self.env["ai.kit.job"].browse(action["res_id"])
        self.process(batch_limit=2)
        self.assertEqual((job.failed_count, job.done_count), (2, 0))
        self.assertIn(f"#{partners[0].id}", job.log)
        self.assertEqual(self.state(partners[0])["state"], "failed")
        with self.assertRaises(AccessError):
            job.with_user(self.user_manager).action_pause()
        job.with_user(self.user_admin).action_cancel()
        self.process()
        self.assertEqual(job.state, "cancelled")
        self.assertFalse(job.pending_ids)

    # -- AI server action ---------------------------------------------

    def action(self, **vals):
        return self.env["ir.actions.server"].create({
            "name": "AI: classify",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "state": "ai_kit",
            "ai_kit_task": "fill",
            "ai_kit_prompt": "Set the job position.",
            "ai_kit_field_ids": [(6, 0, self.Fields._get("res.partner", "function").ids)],
            "ai_kit_user_id": self.user_admin.id,
            "ai_kit_queue": False,
            **vals,
        })

    def run_action(self, action, user=None):
        return action.with_user(user or self.user_admin).with_context(
            active_model="res.partner", active_ids=self.partner.ids, active_id=self.partner.id,
        ).run()

    def test_server_action_fills_fields_as_run_as_user(self):
        action = self.action()
        self.run_action(action)
        self.assertEqual(self.partner.function, "Buyer")
        usage = self.env["ai.kit.usage"].search([("feature", "=", "automation")])
        self.assertEqual(usage.user_id, self.user_admin)

    def test_server_action_in_background_and_in_automation_rule(self):
        action = self.action(ai_kit_queue=True)
        self.run_action(action)
        self.assertFalse(self.partner.function)
        job = self.env["ai.kit.job"].search([("action_id", "=", action.id)])
        self.process()
        self.assertEqual((job.state, self.partner.function), ("done", "Buyer"))
        automation = self.env["base.automation"].create({
            "name": "Classify new contacts",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "trigger": "on_create",
        })
        self.action(ai_kit_queue=True, usage="base_automation", base_automation_id=automation.id)
        created = self.env["res.partner"].create({"name": "Fresh contact"})
        self.process()
        self.assertEqual(created.function, "Buyer")

    def test_server_action_writes_a_note(self):
        self.provider.mock_reply = "Call them back <script>alert(1)</script> on Monday."
        action = self.action(ai_kit_task="note", ai_kit_field_ids=[(5, 0, 0)])
        self.run_action(action)
        note = self.partner.message_ids[0]
        self.assertIn("on Monday", note.body)
        self.assertNotIn("<script>", note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))

    def test_server_action_definition_checks(self):
        with self.assertRaises(ValidationError):
            self.action(ai_kit_user_id=False)
        with self.assertRaises(ValidationError):
            self.action(ai_kit_prompt="  ")
        with self.assertRaises(ValidationError):
            self.action(ai_kit_field_ids=[(5, 0, 0)])

    @mute_logger("odoo.addons.base.models.ir_actions")
    def test_assistant_runs_only_allowed_server_actions(self):
        action = self.action()
        Toolbox = self.env["ai.kit.toolbox"].with_user(self.user_admin)
        args = {"action_id": action.id, "model": "res.partner", "ids": self.partner.ids}
        with self.assertRaisesRegex(Exception, "not allowed for the assistant"):
            Toolbox._prepare("run_server_action", args)
        action.ai_kit_allowed = True
        self.assertEqual(Toolbox._execute("list_actions", {"model": "res.partner"})[1]["res_model"], "res.partner")
        self.assertIn("AI: classify", Toolbox._prepare("run_server_action", args)["title"])
        ok, _outcome = Toolbox._execute("run_server_action", args)
        self.assertTrue(ok)
        self.assertEqual(self.partner.function, "Buyer")
        ok, outcome = self.env["ai.kit.toolbox"].with_user(self.user_ai)._execute("run_server_action", args)
        self.assertFalse(ok)
