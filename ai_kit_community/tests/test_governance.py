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
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .common import AiKitCommon, HTTP_REQUEST, call, script, simple_pdf
from .test_public import CloudCapture

IDENTIFIERS = "Context Partner\ncontext@example.com\n+32 470 12 34 56"


@tagged("post_install", "-at_install")
class TestErasure(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner.write({"phone": "+32 470 12 34 56", "function": "Buyer"})
        cls.keep = cls.env["res.partner"].create({"name": "Bystander Person", "email": "bystander@example.com"})
        cls.collection = cls.env["ai.kit.collection"].create({"name": "Contacts knowledge"})
        cls.env["ai.kit.source"].create([
            {
                "name": "Contacts", "collection_id": cls.collection.id, "kind": "records",
                "model_id": cls.env["ir.model"]._get_id("res.partner"),
                "domain": f"[('id', 'in', {(cls.partner | cls.keep).ids})]",
            },
            {
                "name": "Memo", "collection_id": cls.collection.id, "kind": "text",
                "text": "Meeting memo. Context Partner (context@example.com) asked for a discount. Bystander Person agreed.",
            },
        ]).action_index()

    def setUp(self):
        super().setUp()
        self.company.ai_kit_trace_chats = True
        self.provider.mock_reply = script(
            call("update_record", model="res.partner", ids=[self.partner.id], values={"function": "Director"}),
            "Context Partner is now a director. Reach them at context@example.com.",
        )
        self.conversation = self.env["ai.kit.conversation"].with_user(self.user_admin).create({})
        self.conversation.send_message(
            "Promote Context Partner, phone +32 470 12 34 56",
            context={"res_model": "res.partner", "res_id": self.partner.id},
        )
        self.call = self.conversation.message_ids[-1].tool_call_ids
        self.call.action_approve()
        self.conversation.send_message("", resume=True)
        self.other = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        self.provider.mock_reply = "Bystander Person is a contact."
        self.other.send_message("Who is Bystander Person?")

    def erasure(self, **vals):
        return self.env["ai.kit.erasure"].with_user(self.user_admin).create({
            "partner_id": self.partner.id, "terms": IDENTIFIERS, **vals,
        })

    def stored_text(self):
        """Everything AI Kit keeps, as one text."""
        parts = []
        for model in (
            "ai.kit.conversation", "ai.kit.message", "ai.kit.tool.call", "ai.kit.trace.step", "ai.kit.chunk",
            "ai.kit.audit.entry", "ai.kit.usage", "ai.kit.run", "ai.kit.source",
        ):
            records = self.env[model].sudo().with_context(active_test=False).search([])
            names = [name for name, field in records._fields.items() if field.type in ("char", "text", "json", "html")]
            parts.append(json.dumps(records.read(names), default=str, ensure_ascii=False))
        return "\n".join(parts)

    def test_erasing_a_contact_removes_them_everywhere(self):
        before = self.stored_text()
        for identifier in ("Context Partner", "context@example.com", "+32 470 12 34 56"):
            self.assertIn(identifier, before)
        erasure = self.erasure()
        erasure.action_preview()
        self.assertIn("Would be erased", erasure.report)
        self.assertEqual(self.stored_text(), before, "Counting changes nothing")
        erasure.action_erase()
        after = self.stored_text()
        for identifier in ("Context Partner", "context@example.com", "+32 470 12 34 56", "context partner"):
            self.assertNotIn(identifier, after)
        self.assertIn("[erased]", after)
        self.assertEqual((erasure.state, erasure.terms), ("done", False), "The identifiers do not outlive the erasure")
        self.assertEqual(erasure.erased_by_id, self.user_admin)

    def test_other_people_and_the_contact_record_are_untouched(self):
        self.erasure().action_erase()
        self.assertEqual(self.partner.name, "Context Partner", "The contact itself is managed in Contacts")
        self.assertIn("Bystander Person", self.other.message_ids[0].content)
        memo_source = self.collection.source_ids.filtered(lambda source: source.kind == "text")
        self.assertNotIn("Context Partner", memo_source.text)
        self.assertEqual(memo_source.state, "pending", "A source whose text was scrubbed is indexed again")
        memo_source.action_index()
        chunks = self.env["ai.kit.chunk"].search([("collection_id", "=", self.collection.id)])
        self.assertFalse(chunks.filtered(lambda chunk: chunk.res_id == self.partner.id and chunk.res_model == "res.partner"))
        self.assertTrue(chunks.filtered(lambda chunk: chunk.res_id == self.keep.id))
        memo = chunks.filtered(lambda chunk: not chunk.res_model)
        self.assertIn("Bystander Person agreed", memo.content)
        self.assertIn("[erased]", memo.content)
        question = self.conversation.message_ids[0]
        self.assertFalse(question.context_text)
        self.assertFalse(question.res_id)

    def test_audit_log_stays_verifiable_and_records_the_erasure(self):
        Entry = self.env["ai.kit.audit.entry"]
        self.assertFalse(Entry._find_break())
        self.erasure().action_erase()
        self.assertFalse(Entry._find_break(), "Redacted entries keep their place in the chain")
        redacted = Entry.search([("redacted", "=", True)])
        self.assertTrue(redacted)
        self.assertNotIn("Context Partner", " ".join(redacted.mapped("action_name")))
        last = Entry.search([], order="id desc", limit=1)
        self.assertEqual((last.event, last.user_login), ("erased", "ai_admin"))
        self.assertNotIn("context@example.com", last.summary or "")
        # Tampering with an entry that was not redacted is still detected.
        untouched = Entry.search([("redacted", "=", False), ("event", "!=", "erased")], limit=1)
        if untouched:
            self.env.cr.execute("UPDATE ai_kit_audit_entry SET summary = 'tampered' WHERE id = %s", [untouched.id])
            Entry.invalidate_model()
            self.assertEqual(Entry._find_break(), untouched)

    def test_an_erased_entry_cannot_be_changed_afterwards(self):
        Entry = self.env["ai.kit.audit.entry"]
        self.erasure().action_erase()
        erased = Entry.search([("redacted", "=", True)], limit=1)
        self.assertTrue(erased.redaction_hash)
        self.env.cr.execute("UPDATE ai_kit_audit_entry SET summary = 'tampered' WHERE id = %s", [erased.id])
        Entry.invalidate_model()
        self.assertEqual(Entry._find_break(), erased)

    def test_flagging_an_entry_as_erased_does_not_hide_a_change(self):
        Entry = self.env["ai.kit.audit.entry"]
        entry = Entry.search([("redacted", "=", False)], limit=1)
        self.assertTrue(entry)
        self.env.cr.execute(
            "UPDATE ai_kit_audit_entry SET summary = 'tampered', redacted = TRUE WHERE id = %s", [entry.id],
        )
        Entry.invalidate_model()
        self.assertEqual(Entry._find_break(), entry)

    def test_identifiers_alone_are_enough(self):
        erasure = self.env["ai.kit.erasure"].with_user(self.user_admin).create({"terms": "bystander@example.com\nBystander Person"})
        erasure.action_erase()
        self.assertNotIn("Bystander Person", self.other.message_ids[0].content)
        self.assertIn("Context Partner", self.conversation.message_ids[0].content)

    def test_guards(self):
        with self.assertRaises(UserError):
            self.erasure(terms="ab\nContext Partner").action_erase()
        with self.assertRaises(UserError):
            self.env["ai.kit.erasure"].with_user(self.user_admin).create({}).action_erase()
        with self.assertRaises(AccessError):
            self.env["ai.kit.erasure"].with_user(self.user_manager).create({"terms": "Context Partner"})
        done = self.erasure()
        done.action_erase()
        with self.assertRaises(UserError):
            done.action_erase()


@tagged("post_install", "-at_install")
class TestRetentionAndCompliance(AiKitCommon, HttpCase):

    def age(self, records, days, column="create_date"):
        records.flush_recordset()
        self.env.cr.execute(
            f"UPDATE {records._table} SET {column} = %s WHERE id IN %s",  # noqa: S608 - table and column come from the test
            [fields.Datetime.now() - timedelta(days=days), tuple(records.ids)],
        )
        records.invalidate_recordset()

    def test_retention_deletes_only_what_is_old_and_allowed(self):
        Conversation = self.env["ai.kit.conversation"].with_user(self.user_ai)
        old = Conversation.create({})
        old.send_message("Old question")
        pinned = Conversation.create({"is_pinned": True})
        pinned.send_message("Keep me")
        recent = Conversation.create({})
        recent.send_message("New question")
        self.partner.function = "Buyer"
        self.provider.mock_reply = script(
            call("update_record", model="res.partner", ids=[self.partner.id], values={"function": "Director"}), "Done.",
        )
        waiting = self.env["ai.kit.conversation"].with_user(self.user_admin).create({})
        waiting.send_message("Promote")
        self.assertEqual(waiting.message_ids[-1].state, "waiting")
        self.age(old | pinned | waiting, 40, "last_activity")
        usage = self.env["ai.kit.usage"].search([("conversation_id", "=", old.id)])
        self.age(usage, 40)
        Governance = self.env["ai.kit.governance"]
        Governance._cron_retention()
        self.assertTrue(old.exists(), "Nothing is deleted until a company sets a period")
        self.company.write({"ai_kit_retention_conversations": 30, "ai_kit_retention_usage": 30})
        Governance._cron_retention()
        self.assertFalse(old.exists())
        self.assertFalse(usage.exists())
        self.assertTrue(pinned.exists(), "Pinned conversations are kept")
        self.assertTrue(recent.exists())
        self.assertTrue(waiting.exists(), "A conversation with a pending approval is kept")
        self.assertTrue(self.env["ai.kit.usage"].search([("conversation_id", "=", recent.id)]))

    def test_retention_never_touches_the_audit_log(self):
        self.provider.mock_reply = script(call("search_records", model="res.partner", domain=[]), "Seen.")
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("Look")
        entries = self.env["ai.kit.audit.entry"].search([("conversation_ref", "=", conversation.id)])
        self.assertTrue(entries)
        self.age(conversation, 400, "last_activity")
        self.company.ai_kit_retention_conversations = 1
        self.env["ai.kit.governance"]._cron_retention()
        self.assertFalse(conversation.exists())
        self.assertTrue(entries.exists())
        self.assertFalse(self.env["ai.kit.audit.entry"]._find_break())

    def test_answered_channel_deliveries_are_purged_after_two_days(self):
        channel = self.env["ai.kit.channel"].create({"name": "T", "kind": "telegram", "token": "1:t"})
        Inbound = self.env["ai.kit.channel.message"]
        done = Inbound.create({"channel_id": channel.id, "external_ref": "1", "sender": "7", "state": "done"})
        waiting = Inbound.create({"channel_id": channel.id, "external_ref": "2", "sender": "7", "text": "Hi"})
        self.age(done | waiting, 3)
        self.env["ai.kit.governance"]._cron_retention()
        self.assertFalse(done.exists())
        self.assertTrue(waiting.exists())

    def test_compliance_page_reports_the_configuration(self):
        Governance = self.env["ai.kit.governance"].with_user(self.user_manager)
        checks = {check["key"]: check for check in Governance.get_compliance()["checks"]}
        self.assertEqual(checks["masking"]["state"], "warning")
        self.assertEqual(checks["approvals"]["state"], "ok")
        self.assertEqual(checks["audit"]["state"], "ok")
        self.assertIn("Cloud Provider", checks["providers"]["detail"])
        self.company.ai_kit_mask_pii = True
        self.env.ref("ai_kit_community.ai_kit_tool_update_record").policy = "auto"
        self.env["ai.kit.mcp.key"].create({"name": "Open key", "user_id": self.user_admin.id})
        checks = {check["key"]: check for check in Governance.get_compliance()["checks"]}
        self.assertEqual(checks["masking"]["state"], "ok")
        self.assertEqual(checks["approvals"]["state"], "warning")
        self.assertEqual(checks["mcp_keys"]["state"], "warning")
        with self.assertRaises(AccessError):
            self.env["ai.kit.governance"].with_user(self.user_ai).get_compliance()

    def test_audit_log_export(self):
        self.user_manager.password = "ai_manager_password"
        self.user_ai.password = "ai_user_password"
        self.provider.mock_reply = script(call("search_records", model="res.partner", domain=[]), "Seen.")
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        conversation.send_message("=cmd|' /C calc'!A0")
        self.authenticate("ai_manager", "ai_manager_password")
        response = self.url_open("/ai_kit_community/audit/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.headers["Content-Type"])
        lines = response.text.splitlines()
        self.assertIn("entry_hash", lines[0])
        self.assertGreater(len(lines), 1)
        self.authenticate("ai_user", "ai_user_password")
        denied = self.url_open("/ai_kit_community/audit/export")
        self.assertNotIn("entry_hash", denied.text)


@tagged("post_install", "-at_install")
class TestRequirementCheck(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "hr.applicant" not in cls.env:
            return
        recruiter = cls.env.ref("hr_recruitment.group_hr_recruitment_user")
        cls.user_ai.group_ids = [(4, recruiter.id)]
        cls.job = cls.env["hr.job"].create({
            "name": "Python Developer",
            "requirements": "- Three years of Python\n- Fluent in German\n- Experience with PostgreSQL",
        })
        cls.applicant = cls.env["hr.applicant"].create({
            "partner_name": "Ada Lovelace", "job_id": cls.job.id, "email_from": "ada@example.com",
        })
        cls.resume = cls.env["ir.attachment"].create({
            "name": "resume.pdf", "res_model": "hr.applicant", "res_id": cls.applicant.id,
            "raw": simple_pdf(
                "Ada Lovelace. Five years of Python development at Analytical Engines. Daily work with PostgreSQL."
            ),
        })

    def setUp(self):
        super().setUp()
        if "hr.applicant" not in self.env:
            self.skipTest("Recruitment is not installed")

    def open_check(self, user=None):
        Check = self.env["ai.kit.requirement.check"].with_user(user or self.user_ai)
        return Check.browse(Check.open_for("hr.applicant", self.applicant.id)["res_id"])

    def answer(self, *rows):
        # The mock provider reads a JSON list as a script of answers: the list asked for is its one step.
        self.provider.mock_reply = script(json.dumps([
            {"requirement": number, "verdict": verdict, "evidence": evidence} for number, verdict, evidence in rows
        ]))

    def test_check_gives_evidence_per_requirement_and_nothing_else(self):
        check = self.open_check()
        self.assertEqual(check.state, "draft")
        self.assertIn("Three years of Python", check.requirements)
        self.assertEqual(check.attachment_id, self.resume)
        self.assertFalse(self.env["ai.kit.usage"].search([("feature", "=", "hr")]), "Opening sends nothing")
        self.answer(
            (1, "met", "Five years of Python development"),
            (2, "unclear", ""),
            (3, "met", "Daily work with PostgreSQL"),
        )
        stage_before, priority_before = self.applicant.stage_id, self.applicant.priority
        write_date = self.applicant.write_date
        check.action_check()
        self.assertEqual(check.state, "done", check.error)
        lines = check.line_ids
        self.assertEqual(lines.mapped("requirement"), ["Three years of Python", "Fluent in German", "Experience with PostgreSQL"])
        self.assertEqual(lines.mapped("verdict"), ["met", "unclear", "met"], "Kept in the order of the job's list")
        self.assertEqual(lines[0].evidence, "Five years of Python development")
        self.assertEqual((self.applicant.stage_id, self.applicant.priority), (stage_before, priority_before))
        self.assertEqual(self.applicant.write_date, write_date, "The application is not touched")
        score_like = [
            name for name, field in {**check._fields, **lines._fields}.items()
            if field.type in ("integer", "float", "monetary") and name not in ("id", "sequence", "res_id")
        ]
        self.assertFalse(score_like, "The check stores no number that could serve as a score")

    def test_a_quote_that_is_not_in_the_resume_proves_nothing(self):
        check = self.open_check()
        self.answer(
            (1, "met", "Ten years of Python at Google"),
            (2, "met", ""),
            (3, "not_met", "has never used a database"),
        )
        check.action_check()
        self.assertEqual(check.line_ids.mapped("verdict"), ["unclear", "unclear", "not_met"])
        self.assertFalse(any(check.line_ids.mapped("evidence")))

    def test_the_candidate_name_is_not_sent(self):
        self.company.ai_kit_chat_model_id = self.cloud_model
        capture = CloudCapture(answer=json.dumps([
            {"requirement": 1, "verdict": "unclear", "evidence": ""},
            {"requirement": 2, "verdict": "unclear", "evidence": ""},
            {"requirement": 3, "verdict": "unclear", "evidence": ""},
        ]))
        check = self.open_check()
        with patch(HTTP_REQUEST, capture):
            check.action_check()
        sent = capture.sent_text()
        self.assertNotIn("Ada Lovelace", sent)
        self.assertIn("[candidate]", sent)
        self.assertIn("Do not rate, score, rank", sent)
        self.assertIn("Five years of Python", sent)

    def test_an_unusable_answer_fails_the_check_instead_of_inventing_one(self):
        check = self.open_check()
        self.provider.mock_reply = script(json.dumps([{"requirement": 1, "verdict": "excellent", "evidence": ""}]))
        check.action_check()
        self.assertEqual(check.state, "failed")
        self.assertFalse(check.line_ids)
        self.assertTrue(check.error)

    def test_access_follows_the_application(self):
        Check = self.env["ai.kit.requirement.check"]
        with self.assertRaises(AccessError):
            Check.with_user(self.user_other).open_for("hr.applicant", self.applicant.id)
        with self.assertRaises(UserError):
            Check.with_user(self.user_ai).open_for("res.partner", self.partner.id)
        check = self.open_check()
        with self.assertRaises(AccessError):
            check.with_user(self.user_other).read(["name"])
        self.env["ai.kit.data.rule"].create({
            "model_id": self.env["ir.model"]._get_id("hr.applicant"), "mode": "never",
        })
        with self.assertRaises(UserError):
            self.open_check()

    def test_hr_quick_actions_come_with_the_app_and_never_rate(self):
        QuickAction = self.env["ai.kit.quick.action"].with_user(self.user_ai)
        actions = {action["name"]: action for action in QuickAction.get_for_model("hr.applicant")}
        self.assertEqual(actions["Check the resume against the job"]["kind"], "requirement_check")
        self.assertIn("do not rate, score or rank", actions["Summarise this application"]["prompt"])
        self.assertTrue(QuickAction.get_for_model("hr.job"))
        self.assertTrue(self.env["ai.kit.collection"].search([("key", "=", "hr_policies")]))
        scoring = [name for name in actions if "score" in name.lower() or "rank" in name.lower()]
        self.assertFalse(scoring)
