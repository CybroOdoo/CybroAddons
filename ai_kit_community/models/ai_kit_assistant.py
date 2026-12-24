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
from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import plaintext2html

from .ai_kit_engine import BlockedError

SNAPSHOT_FIELDS = (
    "instructions", "model_id", "tool_mode", "tool_ids", "mcp_tool_ids", "collection_ids", "approval",
    "max_steps", "max_run_tokens", "handoff_ids",
)
STOP_REASONS = {"steps": "step_cap", "tokens": "token_cap", "time": "time_cap"}
MAX_PROMPT_LENGTH = 20_000
# Bookkeeping written by the scheduler and by ordering, not a change of what the assistant does.
UNGUARDED_FIELDS = {"next_run", "sequence"}


class AiKitAssistant(models.Model):
    _name = "ai.kit.assistant"
    _description = "AI Kit Assistant"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Char(
        translate=True, help="One line telling users, and other assistants, what this assistant is for.",
    )
    company_id = fields.Many2one(
        "res.company", string="Company", help="Leave empty to offer the assistant in every company.",
    )
    state = fields.Selection(
        selection=[("draft", "Draft"), ("published", "Published")], required=True, default="draft",
        readonly=True, copy=False,
    )
    instructions = fields.Text(
        help="The assistant's role, what it should and should not do, and how it should answer.",
    )
    model_id = fields.Many2one(
        "ai.kit.model", string="Model", ondelete="set null", domain=[("purpose", "=", "chat")],
        help="Leave empty to use the default assistant model.",
    )
    tool_mode = fields.Selection(
        selection=[
            ("all", "Every available tool"),
            ("selected", "Only the tools chosen below"),
            ("none", "No tools: answers from instructions and knowledge only"),
        ],
        string="Tools", required=True, default="selected",
    )
    tool_ids = fields.Many2many("ai.kit.tool", string="Allowed Tools")
    mcp_tool_ids = fields.Many2many("ai.kit.mcp.tool", string="External Tools")
    collection_ids = fields.Many2many(
        "ai.kit.collection", string="Knowledge",
        help="The assistant answers with these collections at hand. Users only get passages they may read.",
    )
    approval = fields.Selection(
        selection=[
            ("tool", "Follow each tool's own setting"),
            ("ask", "Ask before every change"),
            ("read_only", "Never change data"),
        ],
        string="Changes", required=True, default="ask",
        help="Deleting data and reaching other people always need an approval, whatever is chosen here.",
    )
    max_steps = fields.Integer(
        string="Steps Per Run", default=8,
        help="How many rounds of tool use one answer may take. 0 uses the general setting.",
    )
    max_run_tokens = fields.Integer(
        string="Tokens Per Run", help="The assistant stops once one answer has used this many tokens. 0 for no limit.",
    )
    budget_ids = fields.One2many("ai.kit.budget", "assistant_id", string="Budgets")
    group_ids = fields.Many2many(
        "res.groups", string="Available To", help="Leave empty to offer the assistant to every AI Kit user.",
    )
    handoff_ids = fields.Many2many(
        "ai.kit.assistant", "ai_kit_assistant_handoff_rel", "assistant_id", "target_id",
        string="May Consult", help="Other assistants this one may ask for help. They only look things up.",
    )
    user_id = fields.Many2one(
        "res.users", string="Run As",
        help="Scheduled and automated runs read and change data with this user's access rights and budget. "
             "Pending approvals go to this user.",
    )
    schedule_active = fields.Boolean(string="Run On A Schedule")
    schedule_prompt = fields.Text(string="Scheduled Request", help="What the assistant is asked at each run.")
    interval_number = fields.Integer(string="Every", default=1)
    interval_type = fields.Selection(
        selection=[("hours", "Hours"), ("days", "Days"), ("weeks", "Weeks"), ("months", "Months")],
        default="days", required=True,
    )
    next_run = fields.Datetime(copy=False)
    mention_enabled = fields.Boolean(
        string="Answer When Mentioned",
        help="Mention the assistant with @ in a record's discussion and it answers there, "
             "with the access rights of the person who mentioned it.",
    )
    partner_id = fields.Many2one(
        "res.partner", string="Mention Contact", readonly=True, copy=False, ondelete="set null",
        index="btree_not_null",
    )
    quick_action_ids = fields.One2many("ai.kit.quick.action", "assistant_id", string="Buttons On Records")
    version = fields.Integer(readonly=True, copy=False)
    version_ids = fields.One2many("ai.kit.assistant.version", "assistant_id", string="Versions")
    scenario_ids = fields.One2many("ai.kit.scenario", "assistant_id", string="Test Scenarios")
    scenario_count = fields.Integer(compute="_compute_scenario_counts")
    scenario_failed_count = fields.Integer(compute="_compute_scenario_counts")
    run_ids = fields.One2many("ai.kit.run", "assistant_id", string="Runs")
    run_count = fields.Integer(compute="_compute_run_count")
    has_unpublished_changes = fields.Boolean(compute="_compute_has_unpublished_changes")

    _max_steps_range = models.Constraint(
        "CHECK (max_steps >= 0 AND max_steps <= 50)", "Steps per run must be between 0 and 50.",
    )
    _max_run_tokens_positive = models.Constraint(
        "CHECK (max_run_tokens >= 0)", "Tokens per run cannot be negative.",
    )
    _interval_positive = models.Constraint("CHECK (interval_number > 0)", "The interval must be positive.")

    @api.depends("scenario_ids.state")
    def _compute_scenario_counts(self):
        for assistant in self:
            assistant.scenario_count = len(assistant.scenario_ids)
            assistant.scenario_failed_count = len(assistant.scenario_ids.filtered(lambda s: s.state == "failed"))

    @api.depends("run_ids")
    def _compute_run_count(self):
        counts = dict(self.env["ai.kit.run"]._read_group(
            [("assistant_id", "in", self.ids)], ["assistant_id"], ["__count"],
        ))
        for assistant in self:
            assistant.run_count = counts.get(assistant, 0)

    @api.depends(lambda self: ("state", "version_ids.number", "version_ids.snapshot", *SNAPSHOT_FIELDS))
    def _compute_has_unpublished_changes(self):
        for assistant in self:
            latest = assistant.version_ids.sorted("number", reverse=True)[:1]
            assistant.has_unpublished_changes = (
                assistant.state == "published" and bool(latest) and latest.snapshot != assistant._snapshot()
            )

    @api.constrains("schedule_active", "schedule_prompt", "user_id")
    def _check_schedule(self):
        for assistant in self.filtered("schedule_active"):
            if not (assistant.schedule_prompt or "").strip():
                raise ValidationError(self.env._("Write the request the assistant gets at each scheduled run."))
            if not assistant.user_id:
                raise ValidationError(self.env._("Choose the user scheduled runs are carried out as."))

    @api.constrains("handoff_ids")
    def _check_handoff_ids(self):
        for assistant in self:
            if assistant in assistant.handoff_ids:
                raise ValidationError(self.env._("An assistant cannot consult itself."))

    @api.model_create_multi
    def create(self, vals_list):
        assistants = super().create(vals_list)
        # Checked here, not in a constraint: constraints run as superuser and could not tell who asks.
        for assistant in assistants:
            self.env["ai.kit.engine"]._check_run_as(assistant.user_id)
        assistants._sync_mention_partner()
        return assistants

    def write(self, vals):
        if vals.get("user_id") != self.env.uid and not (vals.keys() <= UNGUARDED_FIELDS):
            # Changing what runs in somebody else's name is as sensitive as choosing them.
            for assistant in self:
                self.env["ai.kit.engine"]._check_run_as(assistant.user_id)
        result = super().write(vals)
        if "user_id" in vals:
            for assistant in self:
                self.env["ai.kit.engine"]._check_run_as(assistant.user_id)
        if "mention_enabled" in vals or "name" in vals or "active" in vals:
            self._sync_mention_partner()
        return result

    def unlink(self):
        # sudo: the mention contacts were created by AI Kit and are archived with their assistant.
        self.partner_id.sudo().action_archive()
        return super().unlink()

    def _sync_mention_partner(self):
        """Keep one contact per assistant that can be mentioned; the mention is how users call it."""
        missing = self.filtered(lambda a: a.mention_enabled and a.active and not a.partner_id)
        # sudo: the contacts are technical data kept in step by AI Kit, whoever edits the assistant.
        partners = self.env["res.partner"].sudo().create([
            {
                "name": assistant.name,
                "comment": Markup("<p>%s</p>") % self.env._("AI Kit assistant. Mention it in a discussion to ask it something."),
            }
            for assistant in missing
        ])
        for assistant, partner in zip(missing, partners):
            assistant.partner_id = partner
        for assistant in self - missing:
            partner = assistant.partner_id.sudo().with_context(active_test=False)
            if partner:
                partner.write({"name": assistant.name, "active": bool(assistant.mention_enabled and assistant.active)})

    # ------------------------------------------------------------------
    # Publishing and versions
    # ------------------------------------------------------------------

    def _snapshot(self):
        self.ensure_one()
        return {
            name: sorted(self[name].ids) if self._fields[name].type == "many2many"
            else self[name].id if self._fields[name].type == "many2one"
            else self[name] or False
            for name in SNAPSHOT_FIELDS
        }

    def action_publish(self):
        """Offer the assistant to users and keep its configuration as a version."""
        for assistant in self:
            if not (assistant.instructions or "").strip():
                raise UserError(self.env._("Write instructions for \"%s\" before publishing it.", assistant.name))
            assistant.version += 1
            assistant.state = "published"
            if assistant.schedule_active and not assistant.next_run:
                assistant.next_run = fields.Datetime.now()
        self.env["ai.kit.assistant.version"].create([
            {"assistant_id": assistant.id, "number": assistant.version, "snapshot": assistant._snapshot()}
            for assistant in self
        ])
        return True

    def action_unpublish(self):
        self.write({"state": "draft"})
        return True

    # ------------------------------------------------------------------
    # Panel
    # ------------------------------------------------------------------

    @api.model
    def get_for_panel(self):
        """Published assistants the current user may talk to."""
        return [
            {"id": assistant.id, "name": assistant.name, "description": assistant.description or ""}
            for assistant in self.search([("state", "=", "published")])
        ]

    # ------------------------------------------------------------------
    # Unattended runs
    # ------------------------------------------------------------------

    def _run(self, prompt, user, trigger, record=None, scenario=None):
        """Let the assistant answer ``prompt`` as ``user`` without anybody watching.

        Changes that need an approval are left pending for ``user``.

        :param record: document the request is about, sent as context
        :returns: the ``ai.kit.run`` row describing what happened
        """
        self.ensure_one()
        prompt = (prompt or "").strip()[:MAX_PROMPT_LENGTH]
        if not self.env["ai.kit.engine"]._usable_run_as(user):
            raise UserError(self.env._("%s can no longer be acted as: the account is archived.", user.name))
        # sudo: only to read which company the run belongs to; whether ``user`` may use the
        # assistant is checked when the conversation binds it.
        company = self.sudo().company_id or user.company_id
        env = self.env(user=user.id, su=False, context={"allowed_company_ids": company.ids, "lang": user.lang})
        # sudo: runs are bookkeeping rows written by AI Kit; users only read their own.
        run = self.env["ai.kit.run"].sudo().create({
            "assistant_id": self.id,
            "user_id": user.id,
            "company_id": company.id,
            "trigger": trigger,
            "prompt": prompt,
            "res_model": record._name if record else False,
            "res_id": record.id if record else False,
        })
        conversation = env["ai.kit.conversation"]
        try:
            # Savepoint: a refused run leaves no empty conversation behind.
            with env.cr.savepoint():
                # sudo: only AI Kit sets where a conversation comes from; it is then used as the user.
                conversation = conversation.sudo().create({
                    "assistant_id": self.id,
                    "origin": trigger,
                    "scenario_id": scenario.id if scenario else False,
                    "user_id": user.id,
                    "company_id": company.id,
                }).with_env(env)
                conversation.send_message(
                    prompt, context={"res_model": record._name, "res_id": record.id} if record else None,
                )
        except BlockedError as error:
            run.write({"state": "blocked", "stop_reason": "budget", "answer": str(error)})
            return run
        except (UserError, AccessError) as error:
            run.write({"state": "failed", "stop_reason": "error", "answer": str(error)})
            return run
        message = conversation.message_ids[-1:]
        # sudo: the engine reads the usage rows of the run it just made.
        usages = message.sudo().usage_ids
        waiting = message.state == "waiting"
        run.write({
            "conversation_id": conversation.id,
            "message_id": message.id,
            "answer": message.content or message.error_message,
            "state": "waiting" if waiting else "failed" if message.state == "error" else "done",
            "stop_reason": STOP_REASONS.get(message.limit_hit)
            or ("approval" if waiting else "error" if message.state == "error" else False),
            "total_tokens": sum(usages.mapped("total_tokens")),
            "cost": sum(usages.mapped("cost")),
            "currency_id": usages[:1].currency_id.id,
            "duration_ms": sum(usages.mapped("duration_ms")),
        })
        return run

    def _run_on_record(self, record, prompt, trigger):
        """Run on one document as the record's user; a mention is answered in the discussion.

        ``self`` is a superuser record: triggers read the configuration on behalf of whoever fired them.
        """
        self.ensure_one()
        run = self._run(prompt, record.env.user, trigger, record=record)
        if trigger == "mention" and "message_ids" in record._fields and run.answer:
            body = plaintext2html(run.answer)
            if run.state == "waiting":
                body += Markup("<p><em>%s</em></p>") % record.env._(
                    "I proposed changes that wait for your approval in the AI Kit panel.",
                )
            record.with_context(ai_kit_no_mention=True).message_post(
                body=record.env["ai.kit.engine"]._mark_generated(body),
                author_id=self.partner_id.id or None,
                message_type="comment", subtype_xmlid="mail.mt_note",
            )
        elif run.state != "done":
            self._notify_run(run)
        return run

    def _notify_run(self, run):
        """Tell the run-as user about a run that needs them or that produced a scheduled answer."""
        self.ensure_one()
        user = run.user_id
        titles = {
            "waiting": self.env._("%s proposes changes that need your approval", self.name),
            "blocked": self.env._("%s could not run: budget or kill switch", self.name),
            "failed": self.env._("%s could not finish its run", self.name),
            "done": self.env._("%s finished its run", self.name),
        }
        body = plaintext2html(run.answer or "")
        if run.stop_reason and run.stop_reason not in ("approval", "error"):
            reasons = dict(run._fields["stop_reason"]._description_selection(self.env))
            body += Markup("<p><strong>%s</strong></p>") % self.env._("Stopped by: %s", reasons[run.stop_reason])
        # sudo: a notification from AI Kit to the run's own user, who may lack rights to notify themselves.
        user.partner_id.sudo().message_notify(
            partner_ids=user.partner_id.ids,
            subject=titles[run.state],
            body=Markup("<p><strong>%s</strong></p>") % titles[run.state] + body,
            email_layout_xmlid="mail.mail_notification_light",
            author_id=self.env.ref("base.partner_root").id,
        )

    def _next_run_after(self, moment):
        self.ensure_one()
        step = relativedelta(**{self.interval_type: self.interval_number})
        next_run = (self.next_run or moment) + step
        while next_run <= moment:
            next_run += step
        return next_run

    @api.model
    def _cron_run_schedules(self):
        """Carry out the scheduled runs that are due, one transaction each."""
        now = fields.Datetime.now()
        # sudo: the scheduler sees every assistant; each run then acts as its own user.
        due = self.sudo().search([
            ("state", "=", "published"), ("schedule_active", "=", True),
            ("next_run", "<=", now), ("user_id", "!=", False),
        ])
        for index, assistant in enumerate(due):
            # Moved first: a run that crashes is not retried in a loop.
            assistant.next_run = assistant._next_run_after(now)
            if self.env["ai.kit.engine"]._usable_run_as(assistant.user_id):
                run = assistant._run(assistant.schedule_prompt, assistant.user_id, "schedule")
                assistant._notify_run(run)
            if not self.env["ir.cron"]._commit_progress(1, remaining=len(due) - index - 1):
                break

    def action_run_now(self):
        """Carry out the scheduled request once, as the configured user."""
        self.ensure_one()
        self.check_access("write")
        self.env["ai.kit.engine"]._check_run_as(self.user_id)
        if not self.user_id or not (self.schedule_prompt or "").strip():
            raise UserError(self.env._("Set the scheduled request and the user to run as first."))
        run = self._run(self.schedule_prompt, self.user_id, "test" if self.state == "draft" else "schedule")
        return run._get_records_action()

    def action_run_scenarios(self):
        self.ensure_one()
        self.scenario_ids.action_run()
        failed = self.scenario_ids.filtered(lambda scenario: scenario.state == "failed")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "danger" if failed else "success",
                "message": self.env._(
                    "%(passed)s of %(total)s scenarios passed.",
                    passed=len(self.scenario_ids) - len(failed), total=len(self.scenario_ids),
                ),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_open_runs(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.act_window"]._for_xml_id("ai_kit_community.ai_kit_run_action")
        action["domain"] = [("assistant_id", "=", self.id)]
        return action
