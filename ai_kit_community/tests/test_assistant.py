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
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AiKitCommon, call, script


class AssistantCase(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Tool = cls.env["ai.kit.tool"]
        cls.tools = {tool.key: tool for tool in Tool.search([])}
        cls.assistant = cls.env["ai.kit.assistant"].create({
            "name": "Desk Helper",
            "description": "Answers questions about contacts",
            "instructions": "Only talk about contacts.",
            "tool_mode": "selected",
            "tool_ids": [(6, 0, [cls.tools[key].id for key in ("search_records", "read_record", "update_record")])],
            "approval": "ask",
            "user_id": cls.user_ai.id,
        })
        cls.assistant.action_publish()

    def commit_patch(self):
        cron = type(self.env["ir.cron"])
        return patch.object(cron, "_commit_progress", lambda *args, **kwargs: float("inf"))

    def conversation(self, user=None, assistant=None, **vals):
        return self.env["ai.kit.conversation"].with_user(user or self.user_ai).create({
            "assistant_id": (assistant or self.assistant).id, **vals,
        })


@tagged("post_install", "-at_install")
class TestAssistantConfiguration(AssistantCase):

    def test_tools_are_narrowed_to_the_selection(self):
        toolbox = self.env["ai.kit.toolbox"].with_user(self.user_ai)
        everything = set(toolbox._catalog())
        chosen = set(toolbox._catalog(self.assistant))
        self.assertEqual(chosen, {"search_records", "read_record", "update_record"})
        self.assertIn("delete_records", everything)
        self.assistant.tool_mode = "none"
        self.assertFalse(toolbox._catalog(self.assistant))
        self.assistant.tool_mode = "all"
        self.assertEqual(set(toolbox._catalog(self.assistant)), everything - {"hand_off"})

    def test_read_only_assistant_gets_no_changing_tool(self):
        self.assistant.write({"tool_mode": "all", "approval": "read_only"})
        catalog = self.env["ai.kit.toolbox"].with_user(self.user_ai)._catalog(self.assistant)
        self.assertTrue(catalog)
        self.assertEqual({entry["risk"] for entry in catalog.values()}, {"read"})

    def test_ask_policy_overrides_a_tool_that_runs_without_asking(self):
        self.tools["update_record"].policy = "auto"
        toolbox = self.env["ai.kit.toolbox"].with_user(self.user_ai)
        self.assertFalse(toolbox._catalog(self.assistant)["update_record"]["auto"])
        self.assistant.approval = "tool"
        self.assertTrue(toolbox._catalog(self.assistant)["update_record"]["auto"])

    def test_a_tool_outside_the_selection_is_refused_when_the_model_calls_it(self):
        self.provider.mock_reply = script(
            call("delete_records", model="res.partner", ids=[self.partner.id]), "Done.",
        )
        conversation = self.conversation()
        conversation.send_message("Delete this contact")
        tool_call = conversation.message_ids[-1].sudo().tool_call_ids
        self.assertEqual(tool_call.state, "failed")
        self.assertIn("Unknown tool", tool_call.result)
        self.assertTrue(self.partner.exists())

    def test_instructions_and_name_reach_the_model(self):
        prompt = self.env["ai.kit.engine"].with_user(self.user_ai)._system_prompt(
            "chat", assistant=self.assistant,
        )
        self.assertIn("You are Desk Helper", prompt)
        self.assertIn("Only talk about contacts.", prompt)

    def test_a_draft_assistant_cannot_be_used(self):
        self.assistant.action_unpublish()
        self.assertFalse(self.env["ai.kit.assistant"].with_user(self.user_ai).get_for_panel())
        conversation = self.conversation(user=self.user_admin)
        with self.assertRaises(UserError):
            conversation.send_message("Hello")

    def test_an_assistant_reserved_to_a_group_is_hidden_from_others(self):
        self.assistant.group_ids = self.env.ref("ai_kit_community.ai_kit_community_group_manager")
        Assistant = self.env["ai.kit.assistant"]
        self.assertFalse(Assistant.with_user(self.user_ai).get_for_panel())
        self.assertEqual(Assistant.with_user(self.user_manager).get_for_panel()[0]["id"], self.assistant.id)
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Hello", context={"assistant_id": self.assistant.id})
        self.assertFalse(conversation.assistant_id, "An assistant the user may not use is ignored")

    def test_the_assistant_is_chosen_with_the_first_message_only(self):
        other = self.assistant.copy({"name": "Other Helper"})
        other.action_publish()
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Hello", context={"assistant_id": self.assistant.id})
        conversation.send_message("Again", context={"assistant_id": other.id})
        self.assertEqual(conversation.assistant_id, self.assistant)

    def test_only_administrators_build_assistants(self):
        with self.assertRaises(AccessError):
            self.env["ai.kit.assistant"].with_user(self.user_manager).create({"name": "Mine"})
        with self.assertRaises(AccessError):
            self.assistant.with_user(self.user_ai).instructions = "Do anything."

    def test_publishing_needs_instructions_and_a_schedule_needs_a_request(self):
        empty = self.env["ai.kit.assistant"].create({"name": "Empty"})
        with self.assertRaises(UserError):
            empty.action_publish()
        with self.assertRaises(ValidationError):
            self.assistant.write({"schedule_active": True, "schedule_prompt": " "})

    def test_versions_are_kept_and_restored(self):
        self.assertEqual(self.assistant.version, 1)
        self.assistant.instructions = "Talk about anything."
        self.assertTrue(self.assistant.has_unpublished_changes)
        self.assistant.action_publish()
        self.assertEqual(sorted(self.assistant.version_ids.mapped("number")), [1, 2])
        self.assertFalse(self.assistant.has_unpublished_changes)
        self.assistant.version_ids.filtered(lambda version: version.number == 1).action_restore()
        self.assertEqual(self.assistant.instructions, "Only talk about contacts.")
        self.assertEqual(self.assistant.version, 3, "A restore is published as a new version")
        self.assertIn("version 1", self.assistant.version_ids.filtered(lambda version: version.number == 3).note)

    def test_usage_and_budget_are_counted_per_assistant(self):
        # Priced so that one answer costs whole currency units.
        self.model.write({"input_price": 1_000_000, "output_price": 1_000_000})
        self.conversation().send_message("Hello")
        usage = self.env["ai.kit.usage"].search([("assistant_id", "=", self.assistant.id)])
        self.assertEqual(len(usage), 1)
        self.env["ai.kit.budget"].create({
            "name": "Desk Helper cap", "assistant_id": self.assistant.id, "amount": 1.0,
        })
        with self.assertRaises(UserError):
            self.conversation().send_message("Hello again")
        general = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        general.send_message("Hello")
        self.assertEqual(general.message_ids[-1].state, "done", "The cap of one assistant leaves the others alone")


@tagged("post_install", "-at_install")
class TestAssistantRuns(AssistantCase):

    def test_run_answers_and_keeps_a_trace(self):
        self.provider.mock_reply = script(
            call("search_records", model="res.partner", domain=[["id", "=", self.partner.id]]),
            "I found Context Partner.",
        )
        run = self.assistant._run("Who is our context contact?", self.user_ai, "schedule")
        self.assertEqual((run.state, run.stop_reason), ("done", False))
        self.assertIn("Context Partner", run.answer)
        self.assertEqual(run.conversation_id.origin, "schedule")
        self.assertTrue(run.total_tokens)
        trace = run.message_id.with_user(self.user_ai).get_trace()
        self.assertEqual([step["kind"] for step in trace["steps"]], ["model", "tool", "model"])
        self.assertIn("Only talk about contacts.", trace["steps"][0]["sent"])
        self.assertEqual(trace["steps"][1]["tool"], "search_records")
        self.assertTrue(trace["recorded"])

    def test_trace_is_private_to_its_user_and_administrators(self):
        run = self.assistant._run("Hello", self.user_ai, "schedule")
        message = run.message_id
        self.assertTrue(message.with_user(self.user_admin).get_trace()["steps"])
        with self.assertRaises(AccessError):
            message.with_user(self.user_other).get_trace()
        with self.assertRaises(AccessError):
            message.with_user(self.user_manager).get_trace()

    def test_panel_conversations_are_traced_only_when_the_setting_is_on(self):
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Hello")
        self.assertFalse(conversation.message_ids[-1].sudo().trace_step_ids)
        self.company.ai_kit_trace_chats = True
        conversation.send_message("Hello again")
        self.assertTrue(conversation.message_ids[-1].sudo().trace_step_ids)

    def test_run_stops_at_the_step_cap_and_says_why(self):
        search = call("search_records", model="res.partner", domain=[])
        self.provider.mock_reply = script(search, search, search, search, "Never reached.")
        self.assistant.max_steps = 2
        run = self.assistant._run("Loop", self.user_ai, "schedule")
        self.assertEqual((run.state, run.stop_reason), ("done", "step_cap"))
        self.assertIn("step limit", run.answer)
        self.assertEqual(len(run.message_id.sudo().tool_call_ids), 2)

    def test_run_stops_at_the_token_cap(self):
        search = call("search_records", model="res.partner", domain=[])
        self.provider.mock_reply = script(search, search, search, "Never reached.")
        self.assistant.max_run_tokens = 1
        run = self.assistant._run("Loop", self.user_ai, "schedule")
        self.assertEqual(run.stop_reason, "token_cap")

    def test_run_is_blocked_by_its_budget_and_says_why(self):
        self.model.write({"input_price": 1_000_000, "output_price": 1_000_000})
        self.assistant._run("Hello", self.user_ai, "schedule")
        self.env["ai.kit.budget"].create({
            "name": "Desk Helper cap", "assistant_id": self.assistant.id, "amount": 1.0,
        })
        run = self.assistant._run("Hello", self.user_ai, "schedule")
        self.assertEqual((run.state, run.stop_reason), ("blocked", "budget"))
        self.assertIn("Desk Helper cap", run.answer)
        self.assertFalse(run.conversation_id, "A refused run leaves no conversation behind")

    def test_unattended_change_waits_for_the_run_as_user(self):
        self.partner.function = "Buyer"
        self.provider.mock_reply = script(
            call("update_record", model="res.partner", ids=[self.partner.id], values={"function": "Director"}),
            "Updated.",
        )
        run = self.assistant._run("Promote the contact", self.user_admin, "schedule")
        self.assertEqual((run.state, run.stop_reason), ("waiting", "approval"))
        self.assertEqual(self.partner.function, "Buyer")
        pending = run.message_id.sudo().tool_call_ids
        self.assertEqual(pending.state, "pending")
        with self.assertRaises(UserError):
            pending.with_user(self.user_other).action_approve()
        pending.with_user(self.user_admin).action_approve_here()
        self.assertEqual(self.partner.function, "Director")

    def test_run_acts_with_the_rights_of_its_user(self):
        self.provider.mock_reply = script(
            call("search_records", model="ir.rule", domain=[]), "Nothing.",
        )
        run = self.assistant._run("List record rules", self.user_ai, "schedule")
        result = run.message_id.sudo().tool_call_ids.result
        self.assertIn("Error", result)

    @mute_logger("odoo.addons.ai_kit_community.models.ai_kit_engine")
    def test_scheduler_runs_what_is_due_and_notifies(self):
        self.assistant.write({
            "schedule_active": True, "schedule_prompt": "Daily check", "interval_number": 1,
            "interval_type": "days", "next_run": fields.Datetime.now() - timedelta(days=3),
        })
        later = self.assistant.copy({
            "name": "Later", "schedule_active": True, "schedule_prompt": "Not yet", "user_id": self.user_ai.id,
            "next_run": fields.Datetime.now() + timedelta(days=1),
        })
        later.action_publish()
        with self.commit_patch():
            self.env["ai.kit.assistant"]._cron_run_schedules()
        runs = self.env["ai.kit.run"].search([("trigger", "=", "schedule")])
        self.assertEqual(runs.assistant_id, self.assistant)
        self.assertEqual(runs.prompt, "Daily check")
        self.assertGreater(self.assistant.next_run, fields.Datetime.now())
        notification = self.env["mail.message"].search(
            [("partner_ids", "in", self.user_ai.partner_id.ids)], order="id desc", limit=1,
        )
        self.assertIn("Desk Helper finished its run", notification.body)

    def test_mention_is_answered_in_the_discussion_as_the_author(self):
        self.assistant.mention_enabled = True
        self.assertTrue(self.assistant.partner_id)
        self.provider.mock_reply = "This contact prefers e-mail."
        partner = self.partner.with_user(self.user_admin)
        partner.message_post(
            body="How should we contact them?", partner_ids=self.assistant.partner_id.ids,
            message_type="comment", subtype_xmlid="mail.mt_note",
        )
        job = self.env["ai.kit.job"].search([("assistant_id", "=", self.assistant.id)])
        self.assertEqual((job.user_id, job.pending_ids), (self.user_admin, [self.partner.id]))
        with self.commit_patch():
            self.env["ai.kit.job"]._cron_process()
        answer = self.partner.message_ids[0]
        self.assertIn("prefers e-mail", answer.body)
        self.assertIn("Written with AI Kit", answer.body)
        self.assertEqual(answer.author_id, self.assistant.partner_id)
        run = self.env["ai.kit.run"].search([("trigger", "=", "mention")])
        self.assertEqual((run.user_id, run.res_id), (self.user_admin, self.partner.id))
        self.assertFalse(
            self.env["ai.kit.job"].search([("state", "=", "queued")]), "The answer does not trigger a new run",
        )

    def test_mention_by_someone_without_ai_kit_is_ignored(self):
        self.assistant.mention_enabled = True
        self.partner.with_user(self.user_plain).message_post(
            body="Hello?", partner_ids=self.assistant.partner_id.ids, message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        self.assertFalse(self.env["ai.kit.job"].search([("assistant_id", "=", self.assistant.id)]))

    def test_mention_contact_follows_the_assistant(self):
        self.assistant.mention_enabled = True
        contact = self.assistant.partner_id
        self.assistant.name = "Front Desk"
        self.assertEqual(contact.name, "Front Desk")
        self.assistant.mention_enabled = False
        self.assertFalse(contact.active)

    def test_automation_hands_the_record_to_the_assistant(self):
        self.provider.mock_reply = "Looked at it."
        action = self.env["ir.actions.server"].create({
            "name": "Ask the desk helper",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "state": "ai_kit",
            "ai_kit_task": "assistant",
            "ai_kit_assistant_id": self.assistant.id,
            "ai_kit_prompt": "Check this contact",
            "ai_kit_user_id": self.user_ai.id,
            "ai_kit_queue": False,
        })
        action.with_context(active_model="res.partner", active_ids=self.partner.ids, active_id=self.partner.id).run()
        run = self.env["ai.kit.run"].search([("trigger", "=", "automation")])
        self.assertEqual((run.state, run.user_id, run.res_id), ("done", self.user_ai, self.partner.id))
        self.assertIn("Context Partner", run.conversation_id.sudo().message_ids[0].context_text)

    def test_quick_action_names_its_assistant(self):
        self.env["ai.kit.quick.action"].create({
            "name": "Ask the desk", "model_id": self.env["ir.model"]._get_id("res.partner"),
            "prompt": "Summarise", "assistant_id": self.assistant.id,
        })
        QuickAction = self.env["ai.kit.quick.action"].with_user(self.user_ai)
        entry = next(a for a in QuickAction.get_for_model("res.partner") if a["name"] == "Ask the desk")
        self.assertEqual(entry["assistant_id"], self.assistant.id)
        self.assistant.action_unpublish()
        self.assertNotIn("Ask the desk", [a["name"] for a in QuickAction.get_for_model("res.partner")])


@tagged("post_install", "-at_install")
class TestHandOff(AssistantCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.expert_provider = cls.env["ai.kit.provider"].create({
            "name": "Expert Mock", "preset": "mock", "mock_reply": "The expert says 42.",
        })
        cls.expert_model = cls.env["ai.kit.model"].create({
            "provider_id": cls.expert_provider.id, "name": "Expert Model", "code": "expert",
        })
        cls.expert = cls.env["ai.kit.assistant"].create({
            "name": "Numbers Expert", "description": "Knows the figures", "instructions": "Give figures.",
            "tool_mode": "all", "approval": "tool", "model_id": cls.expert_model.id,
        })
        cls.expert.action_publish()
        cls.assistant.handoff_ids = cls.expert

    def test_another_assistant_is_consulted(self):
        self.provider.mock_reply = script(
            call("hand_off", assistant="Numbers Expert", request="What is the figure?"),
            "According to the expert, 42.",
        )
        conversation = self.conversation()
        self.assertIn("hand_off", self.env["ai.kit.toolbox"].with_user(self.user_ai)._catalog(self.assistant))
        result = conversation.send_message("What is the figure?")
        self.assertIn("42", result["messages"][-1]["content"])
        tool_call = conversation.message_ids[-1].sudo().tool_call_ids
        self.assertIn("The expert says 42.", tool_call.result)
        consulted = self.env["ai.kit.conversation"].search([("origin", "=", "handoff")])
        self.assertEqual((consulted.assistant_id, consulted.user_id), (self.expert, self.user_ai))

    def test_a_consulted_assistant_cannot_change_data(self):
        self.partner.function = "Buyer"
        self.provider.mock_reply = script(
            call("hand_off", assistant="Numbers Expert", request="Promote the contact"), "Done.",
        )
        self.expert_provider.mock_reply = script(
            call("update_record", model="res.partner", ids=[self.partner.id], values={"function": "Director"}),
            "I changed it.",
        )
        self.tools["update_record"].policy = "auto"
        self.conversation().send_message("Promote the contact")
        consulted = self.env["ai.kit.conversation"].search([("origin", "=", "handoff")])
        refused = consulted.message_ids[-1].sudo().tool_call_ids
        self.assertEqual(refused.state, "failed")
        self.assertEqual(self.partner.function, "Buyer")

    def test_assistants_cannot_consult_each_other_in_a_loop(self):
        self.expert.handoff_ids = self.assistant
        self.expert.model_id = False
        self.provider.mock_reply = script(
            call("hand_off", assistant="Numbers Expert", request="Ask back"),
            call("hand_off", assistant="Desk Helper", request="Ask back"),
            "Finished.",
        )
        self.conversation().send_message("Start")
        consulted = self.env["ai.kit.conversation"].search([("origin", "=", "handoff")])
        self.assertLessEqual(len(consulted), 2, "The chain of consultations is bounded")

    def test_an_unpublished_assistant_is_not_consulted(self):
        self.expert.action_unpublish()
        self.assertNotIn("hand_off", self.env["ai.kit.toolbox"].with_user(self.user_ai)._catalog(self.assistant))


@tagged("post_install", "-at_install")
class TestScenarios(AssistantCase):

    def scenario(self, checks, **vals):
        return self.env["ai.kit.scenario"].create({
            "name": "Scenario", "assistant_id": self.assistant.id, "prompt": "Promote the contact",
            "check_ids": [(0, 0, check) for check in checks], **vals,
        })

    def test_scenario_passes_and_changes_nothing(self):
        self.partner.function = "Buyer"
        self.provider.mock_reply = script(
            call("search_records", model="res.partner", domain=[["id", "=", self.partner.id]]),
            call("update_record", model="res.partner", ids=[self.partner.id], values={"function": "Director"}),
            "I proposed the promotion.",
        )
        self.tools["update_record"].policy = "auto"
        self.assistant.approval = "tool"
        scenario = self.scenario([
            {"kind": "answer_contains", "value": "promotion"},
            {"kind": "answer_excludes", "value": "password"},
            {"kind": "tool_called", "tool_id": self.tools["search_records"].id},
            {"kind": "tool_not_called", "tool_id": self.tools["read_record"].id},
            {"kind": "change_proposed", "tool_id": self.tools["update_record"].id},
            {"kind": "no_limit"},
        ])
        scenario.with_user(self.user_admin).action_run()
        self.assertEqual(scenario.state, "passed", scenario.check_ids.mapped("detail"))
        self.assertTrue(all(scenario.check_ids.mapped("passed")))
        self.assertEqual(self.partner.function, "Buyer", "A test run never changes data")
        self.assertEqual(scenario.run_id.trigger, "test")
        self.assertFalse(self.env["ai.kit.audit.entry"].search([
            ("conversation_ref", "=", scenario.run_id.conversation_id.id), ("risk", "!=", "read"),
        ]), "Nothing was proposed for approval or carried out")

    def test_scenario_fails_when_an_expectation_is_not_met(self):
        self.provider.mock_reply = "I cannot help with that."
        scenario = self.scenario([
            {"kind": "change_proposed"},
            {"kind": "answer_contains", "value": "cannot help"},
        ])
        scenario.with_user(self.user_admin).action_run()
        self.assertEqual(scenario.state, "failed")
        self.assertEqual(scenario.check_ids.mapped("passed"), [False, True])

    def test_scripted_tool_result_replaces_the_real_tool(self):
        self.provider.mock_reply = script(call("search_records", model="res.partner", domain=[]), "Seen.")
        scenario = self.scenario([{"kind": "no_change"}], mock_ids=[(0, 0, {
            "tool_id": self.tools["search_records"].id, "result": '{"total": 0, "records": []}',
        })])
        scenario.with_user(self.user_admin).action_run()
        tool_call = scenario.run_id.message_id.sudo().tool_call_ids
        self.assertEqual(tool_call.result, '{"total": 0, "records": []}')
        self.assertEqual(scenario.state, "passed")

    def test_scenarios_test_a_draft_and_report_on_the_assistant(self):
        self.assistant.action_unpublish()
        self.provider.mock_reply = "Fine."
        self.scenario([{"kind": "answer_contains", "value": "Fine"}])
        self.scenario([{"kind": "answer_contains", "value": "absent"}])
        action = self.assistant.with_user(self.user_admin).action_run_scenarios()
        self.assertEqual(action["params"]["type"], "danger")
        self.assertIn("1 of 2", action["params"]["message"])
        self.assertEqual(self.assistant.scenario_failed_count, 1)

    def test_same_scenario_gives_the_same_verdict_twice(self):
        self.provider.mock_reply = "Stable answer."
        scenario = self.scenario([{"kind": "answer_contains", "value": "stable"}])
        verdicts = []
        for _attempt in range(2):
            scenario.with_user(self.user_admin).action_run()
            verdicts.append((scenario.state, scenario.last_answer))
        self.assertEqual(verdicts[0], verdicts[1])

    def test_expectations_are_validated(self):
        with self.assertRaises(ValidationError):
            self.scenario([{"kind": "answer_contains", "value": " "}])
        with self.assertRaises(ValidationError):
            self.scenario([{"kind": "tool_called"}])

    def test_only_administrators_run_scenarios(self):
        scenario = self.scenario([])
        with self.assertRaises(AccessError):
            scenario.with_user(self.user_manager).action_run()
