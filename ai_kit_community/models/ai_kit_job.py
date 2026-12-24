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
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .ai_kit_engine import BlockedError

_logger = logging.getLogger(__name__)

MAX_RETRIES = 5
MAX_LOG_LENGTH = 4000


class AiKitJob(models.Model):
    _name = "ai.kit.job"
    _description = "AI Kit Bulk Job"
    _order = "id desc"

    name = fields.Char(required=True, readonly=True)
    smart_field_id = fields.Many2one("ai.kit.smart.field", ondelete="cascade", readonly=True)
    action_id = fields.Many2one("ir.actions.server", string="Server Action", ondelete="cascade", readonly=True)
    assistant_id = fields.Many2one("ai.kit.assistant", ondelete="cascade", readonly=True)
    prompt = fields.Text(readonly=True, help="Request the assistant answers for each record.")
    res_model = fields.Char(string="Model", required=True, readonly=True)
    user_id = fields.Many2one(
        "res.users", string="Run As", required=True, ondelete="cascade", readonly=True, index=True,
    )
    company_id = fields.Many2one(
        "res.company", required=True, ondelete="cascade", readonly=True, default=lambda self: self.env.company,
    )
    state = fields.Selection(
        selection=[
            ("queued", "Queued"),
            ("running", "Running"),
            ("paused", "Paused"),
            ("done", "Done"),
            ("cancelled", "Cancelled"),
            ("failed", "Failed"),
        ],
        required=True, default="queued", readonly=True, index=True,
    )
    pending_ids = fields.Json(readonly=True)
    total = fields.Integer(readonly=True)
    done_count = fields.Integer(string="Processed", readonly=True)
    failed_count = fields.Integer(string="Failed Records", readonly=True)
    progress = fields.Float(compute="_compute_progress")
    message = fields.Char(string="Status Note", readonly=True)
    log = fields.Text(string="Failures", readonly=True)
    next_run = fields.Datetime(readonly=True)
    retry_count = fields.Integer(readonly=True)

    @api.depends("total", "done_count", "failed_count")
    def _compute_progress(self):
        for job in self:
            job.progress = 100.0 * (job.done_count + job.failed_count) / job.total if job.total else 0.0

    @api.model
    def _enqueue(self, name, res_model, res_ids, user, smart_field=None, action=None, assistant=None, prompt=None):
        """Queue records for background processing, joining a waiting job for the same work.

        :param assistant: with ``prompt``, an assistant mentioned on the records
        """
        # sudo: jobs are created by the engine on behalf of whoever triggered the change.
        Job = self.sudo()
        job = Job.search([
            ("state", "=", "queued"), ("done_count", "=", 0), ("failed_count", "=", 0),
            ("smart_field_id", "=", smart_field.id if smart_field else False),
            ("action_id", "=", action.id if action else False),
            ("assistant_id", "=", assistant.id if assistant else False),
            ("prompt", "=", prompt or False),
            ("res_model", "=", res_model),
            ("user_id", "=", user.id),
        ], limit=1)
        if job:
            pending = list(dict.fromkeys([*(job.pending_ids or []), *res_ids]))
            job.write({"pending_ids": pending, "total": len(pending)})
        else:
            job = Job.create({
                "name": name,
                "res_model": res_model,
                "user_id": user.id,
                "company_id": (user.company_id or self.env.company).id,
                "smart_field_id": smart_field.id if smart_field else False,
                "action_id": action.id if action else False,
                "assistant_id": assistant.id if assistant else False,
                "prompt": prompt or False,
                "pending_ids": list(dict.fromkeys(res_ids)),
                "total": len(set(res_ids)),
            })
        self.env.ref("ai_kit_community.ai_kit_job_cron")._trigger()
        return job

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_pause(self):
        self.filtered(lambda job: job.state in ("queued", "running")).write({
            "state": "paused", "message": self.env._("Paused by %s", self.env.user.name),
        })

    def action_resume(self):
        jobs = self.filtered(lambda job: job.state in ("paused", "failed"))
        jobs.write({"state": "queued", "message": False, "retry_count": 0, "next_run": False})
        if jobs:
            self.env.ref("ai_kit_community.ai_kit_job_cron")._trigger()

    def action_cancel(self):
        self.filtered(lambda job: job.state not in ("done", "cancelled")).write({
            "state": "cancelled", "pending_ids": [], "message": self.env._("Cancelled by %s", self.env.user.name),
        })

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    def _process_one(self, res_id):
        """Process one record as the job's user; raises on failure."""
        self.ensure_one()
        if not self.env["ai.kit.engine"]._usable_run_as(self.user_id):
            raise UserError(self.env._("%s can no longer be acted as: the account is archived.", self.user_id.name))
        env = self.env(user=self.user_id.id, su=False, context=dict(self.env.context, allowed_company_ids=self.company_id.ids))
        record = env[self.res_model].browse(res_id).exists()
        if not record:
            return
        if self.smart_field_id:
            self.smart_field_id.with_env(env)._fill(record)
        elif self.action_id:
            self.action_id.with_env(env).sudo()._ai_kit_process(record)
        elif self.assistant_id:
            run = self.assistant_id._run_on_record(record, self.prompt, "mention")
            if run.state in ("failed", "blocked"):
                self._append_log(f"#{res_id}: {(run.answer or '')[:300]}")

    def _append_log(self, text):
        self.log = ((self.log or "") + text + "\n")[-MAX_LOG_LENGTH:]

    def _step(self):
        """Process the next record of the job. Returns ``False`` when the job should rest."""
        self.ensure_one()
        pending = list(self.pending_ids or [])
        if not pending:
            self.write({"state": "done", "message": False})
            return False
        res_id = pending[0]
        try:
            with self.env.cr.savepoint():
                self._process_one(res_id)
        except BlockedError as error:
            # Budget used up or AI turned off: keep the remaining records for later.
            self.write({"state": "paused", "message": str(error)[:250]})
            return False
        except (UserError, AccessError) as error:
            text = str(error)
            provider_trouble = self.env["ai.kit.usage"].sudo().search_count([  # sudo: reading the outcome of the job's own call
                ("user_id", "=", self.user_id.id), ("status", "=", "error"),
                ("error_kind", "in", ("rate_limit", "server", "timeout", "connection", "auth")),
                ("create_date", ">=", fields.Datetime.now() - timedelta(seconds=30)),
            ]) if not isinstance(error, AccessError) else 0
            if provider_trouble:
                retries = self.retry_count + 1
                if retries > MAX_RETRIES:
                    self.write({"state": "failed", "message": text[:250]})
                else:
                    self.write({
                        "state": "queued", "retry_count": retries, "message": text[:250],
                        "next_run": fields.Datetime.now() + timedelta(minutes=2 ** retries),
                    })
                return False
            self._append_log(f"#{res_id}: {text[:300]}")
            if self.smart_field_id:
                self.smart_field_id._set_state(
                    self.env[self.res_model].browse(res_id), {"state": "failed", "error": text[:250]},
                )
            self.write({"pending_ids": pending[1:], "failed_count": self.failed_count + 1})
            return True
        self.write({
            "pending_ids": pending[1:], "done_count": self.done_count + 1, "retry_count": 0,
            "state": "running", "message": False,
        })
        return True

    @api.model
    def _cron_process(self, batch_limit=200):
        """Work through queued jobs, committing after each record so progress is visible and durable."""
        domain = [
            ("state", "in", ("queued", "running")),
            "|", ("next_run", "=", False), ("next_run", "<=", fields.Datetime.now()),
        ]
        cron = self.env["ir.cron"]
        processed = 0
        for job in self.search(domain, order="id"):
            while processed < batch_limit:
                # Another transaction may have paused or cancelled the job meanwhile.
                job.invalidate_recordset(["state", "pending_ids"])
                if job.state not in ("queued", "running"):
                    break
                keep_going = job._step()
                processed += 1
                remaining_time = cron._commit_progress(1, remaining=len(job.pending_ids or []))
                if not keep_going:
                    break
                if not remaining_time:
                    return
            else:
                break
        if self.search_count(domain, limit=1):
            self.env.ref("ai_kit_community.ai_kit_job_cron")._trigger()
