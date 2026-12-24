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
from datetime import UTC, datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import format_date, formatLang

USER_GROUP = "ai_kit_community.ai_kit_community_group_user"
MANAGER_GROUP = "ai_kit_community.ai_kit_community_group_manager"
ADMIN_GROUP = "ai_kit_community.ai_kit_community_group_admin"
PERIODS = ("7", "30", "month")
TOP_ROWS = 5
RECENT_CONVERSATIONS = 5
EXPIRY_WARNING_DAYS = 14


class AiKitDashboard(models.AbstractModel):
    _name = "ai.kit.dashboard"
    _description = "AI Kit Dashboard"

    @api.model
    def get_dashboard(self, period="30"):
        """Figures for the landing page; each block is only filled for the roles that may see it."""
        user = self.env.user
        if not user.has_group(USER_GROUP):
            raise AccessError(self.env._("The dashboard is reserved to AI Kit users."))
        if period not in PERIODS:
            raise UserError(self.env._("Unknown period."))
        start = self._period_start(period)
        is_manager = user.has_group(MANAGER_GROUP)
        is_admin = user.has_group(ADMIN_GROUP)
        return {
            "period": period,
            "company": ", ".join(self.env.companies.mapped("name")),
            "disabled": self.env["ai.kit.engine"]._is_disabled(),
            "mine": self._mine(start),
            "team": self._team(start) if is_manager else False,
            "setup": self._setup(start) if is_admin else False,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _period_start(self, period):
        """First moment of the period in the user's timezone, as a naive UTC datetime."""
        day = fields.Date.context_today(self)
        day = day.replace(day=1) if period == "month" else day - timedelta(days=int(period) - 1)
        return datetime.combine(day, time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)

    @api.model
    def _cost_text(self, rows):
        """Format ``[(currency, cost)]`` as one amount per currency."""
        amounts = [
            formatLang(self.env, cost, currency_obj=currency)
            for currency, cost in rows
            if currency and cost
        ]
        return ", ".join(amounts) or formatLang(self.env, 0.0, currency_obj=self.env.company.currency_id)

    @api.model
    def _link(self, name, model, domain):
        return {"name": name, "model": model, "domain": domain}

    # ------------------------------------------------------------------
    # Everyone
    # ------------------------------------------------------------------

    @api.model
    def _mine(self, start):
        user = self.env.user
        _ = self.env._
        companies = self.env.companies.ids
        usage_domain = [("user_id", "=", user.id), ("company_id", "in", companies), ("create_date", ">=", start)]
        rows = self.env["ai.kit.usage"]._read_group(usage_domain, ["currency_id"], ["request_count:sum", "cost:sum"])
        approvals_domain = [("user_id", "=", user.id), ("state", "=", "pending")]
        reviews_domain = [("user_id", "=", user.id), ("state", "=", "extracted")]
        conversations = self.env["ai.kit.conversation"].search(
            [("user_id", "=", user.id), ("origin", "=", "panel")],
            order="last_activity desc, id desc", limit=RECENT_CONVERSATIONS,
        )
        return {
            "approvals": self.env["ai.kit.tool.call"].search_count(approvals_domain),
            "approvals_link": self._link(_("Waiting for my approval"), "ai.kit.tool.call", approvals_domain),
            "reviews": self.env["ai.kit.extraction"].search_count(reviews_domain),
            "reviews_link": self._link(_("Documents to review"), "ai.kit.extraction", reviews_domain),
            "requests": sum(requests or 0 for _currency, requests, _cost in rows),
            "requests_link": self._link(_("My usage"), "ai.kit.usage", usage_domain),
            "cost": self._cost_text([(currency, cost) for currency, _requests, cost in rows]),
            "budget": self._my_budget(),
            "conversations": [
                {
                    "id": conversation.id,
                    "name": conversation.name,
                    "date": format_date(self.env, conversation.last_activity),
                }
                for conversation in conversations
            ],
        }

    @api.model
    def _my_budget(self):
        """The limit the user is closest to: its name and how much of it is used, never the amounts."""
        user = self.env.user
        # sudo: users are subject to budgets they cannot read; only a name and a percentage leave.
        budgets = self.env["ai.kit.budget"].sudo().search([
            ("company_id", "=", self.env.company.id), ("user_id", "in", [False, user.id]),
        ])
        if not budgets:
            return False
        totals = budgets._read_spending()
        best = False
        for budget in budgets:
            scoped_user_id = user.id if (budget.per_user or budget.user_id) else False
            percent = 100 * budget._spent_for(totals, scoped_user_id) / budget.amount
            if not best or percent > best["percent"]:
                best = {
                    "name": budget.name,
                    "percent": round(percent, 1),
                    "state": "danger" if percent >= 100 else "warning" if percent >= budget.warning_percent else "ok",
                }
        return best

    # ------------------------------------------------------------------
    # Managers
    # ------------------------------------------------------------------

    @api.model
    def _team(self, start):
        _ = self.env._
        Usage = self.env["ai.kit.usage"]
        companies = self.env.companies.ids
        domain = [("company_id", "in", companies), ("create_date", ">=", start)]

        calls = failed = requests = local = duration = completed = 0
        for status, is_local, count, request_count, duration_sum in Usage._read_group(
            domain, ["status", "is_local"], ["__count", "request_count:sum", "duration_ms:sum"],
        ):
            calls += count
            requests += request_count or 0
            if status == "error":
                failed += count
            if status == "ok":
                completed += count
                duration += duration_sum or 0
            if is_local:
                local += count

        by_user = Usage._read_group(domain, ["user_id"], ["request_count:sum"], order="request_count:sum desc")
        by_model = Usage._read_group(
            [*domain, ("model_id", "!=", False)], ["model_id"], ["request_count:sum"],
            order="request_count:sum desc", limit=TOP_ROWS,
        )
        by_assistant = Usage._read_group(
            [*domain, ("assistant_id", "!=", False)], ["assistant_id"], ["request_count:sum"],
            order="request_count:sum desc", limit=TOP_ROWS,
        )
        costs = Usage._read_group(domain, ["currency_id"], ["cost:sum"])

        def top(rows):
            return [{"id": record.id, "name": record.display_name, "requests": count or 0} for record, count in rows]

        action_domain = [("company_id", "in", companies), ("risk", "!=", "read"), ("create_date", ">=", start)]
        actions = dict(self.env["ai.kit.tool.call"]._read_group(action_domain, ["state"], ["__count"]))
        feedback_domain = [("feedback", "!=", False), ("company_id", "in", companies), ("create_date", ">=", start)]
        feedback = dict(self.env["ai.kit.message"]._read_group(feedback_domain, ["feedback"], ["__count"]))
        session_domain = [("company_id", "in", companies), ("create_date", ">=", start)]
        Session = self.env["ai.kit.bot.session"]
        sources = dict(Session._read_group(session_domain, ["source"], ["__count"]))
        budgets = self.env["ai.kit.budget"].search([("company_id", "in", companies)])

        return {
            "requests": requests,
            "requests_link": self._link(_("Usage"), "ai.kit.usage", domain),
            "users": len([user for user, _count in by_user if user]),
            "cost": self._cost_text(costs),
            "failure_percent": round(100 * failed / calls, 1) if calls else 0.0,
            "failures_link": self._link(_("Failed requests"), "ai.kit.usage", [*domain, ("status", "=", "error")]),
            "seconds": round(duration / completed / 1000, 1) if completed else 0.0,
            "local_percent": round(100 * local / calls) if calls else 0,
            "chart": self._chart(domain, start),
            "top_users": top([row for row in by_user if row[0]][:TOP_ROWS]),
            "top_models": top(by_model),
            "top_assistants": top(by_assistant),
            "budgets": [
                {
                    "id": budget.id,
                    "name": budget.name,
                    "percent": round(budget.spent_percent, 1),
                    "state": "danger" if budget.spent_percent >= 100
                    else "warning" if budget.spent_percent >= budget.warning_percent else "ok",
                    "spent": formatLang(self.env, budget.spent, currency_obj=budget.currency_id),
                    "amount": formatLang(self.env, budget.amount, currency_obj=budget.currency_id),
                }
                for budget in budgets.sorted("spent_percent", reverse=True)[:TOP_ROWS]
            ],
            "actions": {
                "done": actions.get("done", 0),
                "pending": actions.get("pending", 0),
                "rejected": actions.get("rejected", 0),
                "undone": actions.get("undone", 0),
                "link": self._link(_("Changes made by AI"), "ai.kit.tool.call", action_domain),
            },
            "feedback": {
                "up": feedback.get("up", 0),
                "down": feedback.get("down", 0),
                "link": self._link(_("Feedback"), "ai.kit.message", feedback_domain),
            },
            "channels": {
                "website": sources.get("website", 0),
                "telegram": sources.get("telegram", 0),
                "whatsapp": sources.get("whatsapp", 0),
                "human": Session.search_count([*session_domain, ("state", "=", "human")]),
                "link": self._link(_("Public chats"), "ai.kit.bot.session", session_domain),
            },
        }

    @api.model
    def _chart(self, domain, start):
        """Requests per day, one series per feature, with every day of the period on the axis."""
        Usage = self.env["ai.kit.usage"]
        first = start.replace(tzinfo=UTC).astimezone(self.env.tz).date()
        today = fields.Date.context_today(self)
        days = [first + timedelta(days=offset) for offset in range((today - first).days + 1)]
        position = {day: index for index, day in enumerate(days)}
        labels = dict(Usage._fields["feature"]._description_selection(self.env))
        series = {}
        for day, feature, count in Usage._read_group(domain, ["create_date:day", "feature"], ["request_count:sum"]):
            index = position.get(day.date() if isinstance(day, datetime) else day)
            if index is not None:
                series.setdefault(feature, [0] * len(days))[index] += count or 0
        return {
            "labels": [format_date(self.env, day, date_format="d MMM") for day in days],
            "datasets": [
                {"label": labels[feature], "data": series[feature]} for feature in labels if feature in series
            ],
        }

    # ------------------------------------------------------------------
    # Administrators
    # ------------------------------------------------------------------

    @api.model
    def _setup(self, start):
        _ = self.env._
        company = self.env.company
        engine = self.env["ai.kit.engine"]
        Provider = self.env["ai.kit.provider"]
        providers = Provider.search([("preset", "!=", "mock")])
        chat_model = engine._select_model("chat", raise_if_none=False)
        issues = []

        def issue(key, state, label, detail, action=False, link=False):
            issues.append({"key": key, "state": state, "label": label, "detail": detail, "action": action, "link": link})

        if engine._is_disabled():
            issue("disabled", "danger", _("AI Kit is turned off"), _("The kill switch stops every AI request."),
                  action="ai_kit_community.res_config_settings_action")
        if not chat_model:
            issue("no_model", "danger", _("No chat model"),
                  _("Add a key to a provider and fetch its models, or the assistant cannot answer."),
                  action="ai_kit_community.ai_kit_provider_action")
        failed = providers.filtered(lambda provider: provider.state == "error")
        if failed:
            issue("provider_failed", "warning", _("Provider connection failed"), ", ".join(failed.mapped("name")),
                  link=self._link(_("Providers"), "ai.kit.provider", [("id", "in", failed.ids)]))
        keyless = providers.filtered(
            lambda provider: provider.model_ids and not provider.is_local
            and not provider.has_api_key and not provider.allow_personal_keys
        )
        if keyless:
            issue("provider_keyless", "warning", _("Provider without a key"), ", ".join(keyless.mapped("name")),
                  link=self._link(_("Providers"), "ai.kit.provider", [("id", "in", keyless.ids)]))
        source_domain = [("state", "=", "failed")]
        sources = self.env["ai.kit.source"].search_count(source_domain)
        if sources:
            issue("sources", "warning", _("Knowledge sources not indexed"),
                  _("%s sources failed and are not searched.", sources),
                  link=self._link(_("Failed sources"), "ai.kit.source", source_domain))
        server_domain = [("state", "=", "error")]
        servers = self.env["ai.kit.mcp.server"].search(server_domain)
        if servers:
            issue("servers", "warning", _("External tool server unreachable"), ", ".join(servers.mapped("name")),
                  link=self._link(_("External tool servers"), "ai.kit.mcp.server", server_domain))
        limit = fields.Date.add(fields.Date.context_today(self), days=EXPIRY_WARNING_DAYS)
        key_domain = [("company_id", "in", self.env.companies.ids), ("expiration_date", "<=", limit)]
        keys = self.env["ai.kit.mcp.key"].search_count(key_domain)
        if keys:
            issue("keys", "warning", _("MCP access keys expiring"),
                  _("%(count)s keys have expired or expire within %(days)s days.", count=keys, days=EXPIRY_WARNING_DAYS),
                  link=self._link(_("Expiring keys"), "ai.kit.mcp.key", key_domain))
        job_domain = [("company_id", "in", self.env.companies.ids), ("state", "=", "failed"), ("create_date", ">=", start)]
        jobs = self.env["ai.kit.job"].search_count(job_domain)
        if jobs:
            issue("jobs", "warning", _("Bulk jobs failed"), _("%s jobs stopped with an error.", jobs),
                  link=self._link(_("Failed bulk jobs"), "ai.kit.job", job_domain))

        steps = [
            {
                "key": "provider", "label": _("Add a key to a provider, or connect a local one"),
                "done": bool(providers.filtered(lambda provider: provider.has_api_key or provider.is_local)),
                "action": "ai_kit_community.ai_kit_provider_action",
            },
            {
                "key": "models", "label": _("Fetch the provider's models"),
                "done": bool(providers.model_ids.filtered(lambda model: model.active and model.purpose == "chat")),
                "action": "ai_kit_community.ai_kit_provider_action",
            },
            {
                "key": "default", "label": _("Choose the default chat model"),
                "done": bool(company.ai_kit_chat_model_id),
                "action": "ai_kit_community.res_config_settings_action",
            },
            {
                "key": "chat", "label": _("Ask the assistant a first question"),
                "done": bool(self.env["ai.kit.usage"].search_count(
                    [("company_id", "=", company.id), ("feature", "=", "chat"), ("status", "=", "ok")], limit=1,
                )),
                "action": False,
            },
        ]
        return {
            "issues": issues,
            "first_run": False if all(step["done"] for step in steps) else steps,
        }
