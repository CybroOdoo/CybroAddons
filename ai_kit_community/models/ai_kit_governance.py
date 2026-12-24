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

from odoo import api, fields, models

MANAGER_GROUP = "ai_kit_community.ai_kit_community_group_manager"
# Deliveries already answered are only kept long enough to recognise a replay.
CHANNEL_MESSAGE_DAYS = 2
BATCH = 2000


class AiKitGovernance(models.AbstractModel):
    _name = "ai.kit.governance"
    _description = "AI Kit Governance"

    # ------------------------------------------------------------------
    # Retention
    # ------------------------------------------------------------------

    @api.model
    def _purge(self, model_name, domain):
        # sudo: retention applies to every user's rows; it runs from the scheduler.
        records = self.env[model_name].sudo().with_context(active_test=False).search(domain, limit=BATCH)
        if model_name == "ai.kit.extraction":
            # Only files uploaded for the reading itself: the link is a field its owner can change.
            records.attachment_id.filtered(
                lambda attachment: attachment.res_model == model_name and attachment.res_id in records.ids
            ).unlink()
        records.unlink()
        return len(records)

    @api.model
    def _cron_retention(self):
        """Delete what each company no longer wants to keep. Audit entries are never deleted."""
        now = fields.Datetime.now()
        removed = self._purge("ai.kit.channel.message", [
            ("state", "!=", "new"), ("create_date", "<", now - timedelta(days=CHANNEL_MESSAGE_DAYS)),
        ])
        # A change still waiting for its user's decision keeps its conversation alive.
        # sudo: retention runs from the scheduler over every user's rows.
        waiting = self.env["ai.kit.tool.call"].sudo().search([("state", "=", "pending")]).conversation_id
        # sudo: the scheduler applies each company's own settings.
        for company in self.env["res.company"].sudo().search([]):
            scope = [("company_id", "=", company.id)]
            rules = (
                (company.ai_kit_retention_conversations, "ai.kit.conversation", "last_activity", [
                    ("is_pinned", "=", False), ("id", "not in", waiting.ids),
                ]),
                (company.ai_kit_retention_conversations, "ai.kit.run", "create_date", []),
                (company.ai_kit_retention_usage, "ai.kit.usage", "create_date", []),
                (company.ai_kit_retention_traces, "ai.kit.trace.step", "create_date", []),
                (company.ai_kit_retention_documents, "ai.kit.extraction", "create_date", [
                    ("state", "in", ("done", "discarded", "failed")),
                ]),
                (company.ai_kit_retention_public, "ai.kit.bot.session", "create_date", []),
            )
            for days, model_name, date_field, extra in rules:
                if days > 0:
                    removed += self._purge(
                        model_name, [*scope, (date_field, "<", now - timedelta(days=days)), *extra],
                    )
        return removed

    # ------------------------------------------------------------------
    # Compliance page
    # ------------------------------------------------------------------

    @api.model
    def get_compliance(self):
        """Facts an organisation needs to judge how it uses AI, for the compliance page."""
        self.env["ai.kit.audit.entry"].browse().check_access("read")
        company = self.env.company
        engine = self.env["ai.kit.engine"]
        _ = self.env._
        # sudo: counting configuration managers may not all read (keys, servers); only totals leave.
        Provider = self.env["ai.kit.provider"].sudo()
        cloud = Provider.search([("is_local", "=", False), ("preset", "!=", "mock")])
        local = Provider.search([("is_local", "=", True), ("preset", "!=", "mock")])
        rules = self.env["ai.kit.data.rule"].sudo().search_count([])
        budgets = self.env["ai.kit.budget"].sudo().search_count([("company_id", "=", company.id)])
        auto_tools = self.env["ai.kit.tool"].sudo().search([("policy", "=", "auto"), ("risk", "!=", "read")])
        keys = self.env["ai.kit.mcp.key"].sudo().search([("company_id", "=", company.id)])
        open_keys = keys.filtered(lambda key: not key.expiration_date)
        external_tools = self.env["ai.kit.mcp.tool"].sudo().search([
            ("enabled", "=", True), ("server_id.is_local", "=", False),
        ])
        bots = self.env["ai.kit.bot"].sudo().search([("company_id", "=", company.id), ("state", "=", "published")])
        broken = self.env["ai.kit.audit.entry"]._find_break()
        retention = [company.ai_kit_retention_conversations, company.ai_kit_retention_usage]

        def row(key, label, state, detail):
            return {"key": key, "label": label, "state": state, "detail": detail}

        checks = [
            row("kill_switch", _("Kill switch"), "warning" if engine._is_disabled() else "ok",
                _("AI Kit is turned off for everyone.") if engine._is_disabled()
                else _("Available in Settings: one switch stops every AI request at once.")),
            row("providers", _("Where data goes"), "info" if cloud else "ok",
                _("%(cloud)s cloud providers (%(names)s), %(local)s local.", cloud=len(cloud),
                  names=cloud.mapped("name") or "-", local=len(local))),
            row("masking", _("Personal data masking"), "ok" if company.ai_kit_mask_pii else "warning",
                _("E-mail addresses, phone numbers, bank and card numbers are replaced before a request leaves.")
                if company.ai_kit_mask_pii else _("Off: personal data in records is sent to providers as it is.")),
            row("data_rules", _("Data kept away from AI"), "ok" if rules else "info",
                _("%s rules exclude models or fields.", rules)),
            row("approvals", _("Human approval of changes"), "warning" if auto_tools else "ok",
                _("These tools change data without asking: %s", auto_tools.mapped("name"))
                if auto_tools else _("Every change the assistant proposes waits for the user's approval.")),
            row("audit", _("Audit log"), "danger" if broken else "ok",
                _("An entry was altered or removed. Verify the log.") if broken
                else _("Every proposed and executed action is logged, and the log is intact.")),
            row("budgets", _("Spending limits"), "ok" if budgets else "info",
                _("%s budgets are set for this company.", budgets)),
            row("retention", _("Retention"), "ok" if all(retention) else "info",
                _("Conversations are kept %(conversations)s days, the usage log %(usage)s days (0 = no limit).",
                  conversations=retention[0], usage=retention[1])),
            row("marking", _("AI-written content is marked"), "ok" if company.ai_kit_mark_generated else "warning",
                _("Notes and messages posted by the assistant say they were written with AI.")
                if company.ai_kit_mark_generated else _("Off: posted notes and messages carry no AI mark.")),
            row("traces", _("Traces of panel conversations"), "info" if company.ai_kit_trace_chats else "ok",
                _("Kept: administrators can read what users sent to the model.")
                if company.ai_kit_trace_chats else _("Not kept. Only runs of custom assistants and tests are traced.")),
            row("bots", _("Public chat bots"), "ok",
                _("%s published. Each shows its AI notice before the visitor writes, and answers from its knowledge only.", len(bots))),
            row("mcp_keys", _("Programs connected through MCP"), "warning" if open_keys else "ok",
                _("%(total)s keys, %(open)s without an expiry date.", total=len(keys), open=len(open_keys))),
            row("external_tools", _("External tools"), "info" if external_tools else "ok",
                _("%s tools of outside servers are allowed. Their output is treated as untrusted.", len(external_tools))),
        ]
        if "hr.applicant" in self.env:
            checks.append(row(
                "hr", _("Recruitment"), "ok",
                _("AI Kit never scores, ranks or rejects candidates. The resume check shows evidence per requirement and a person decides."),
            ))
        return {"company": company.name, "checks": checks}
