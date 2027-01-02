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
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Waiting runs resumed per cron batch. Each run is committed on its own, so a
# crash or a timeout never loses more than one run's work.
RESUME_BATCH_SIZE = 200

# How often a "Wait until" step checks its condition again.
WAIT_CHECK_INTERVAL = timedelta(minutes=15)

# Finished runs deleted per autovacuum call.
CLEANUP_BATCH_SIZE = 5000


class WorkflowStudioRun(models.Model):
    """Progress of one record through a workflow.

    A run executes its steps inside a savepoint, one segment at a time: from
    the start, or from a resume, until it reaches a pause (Delay, Wait until)
    or the end. When a step raises, the whole segment is rolled back and the
    run is marked ``failed``, still pointing at the step where the segment
    began, so that a retry replays the segment from a clean state.
    """
    _name = 'workflow.studio.run'
    _description = "Workflow Run"
    _order = 'id desc'

    automation_id = fields.Many2one(
        comodel_name='base.automation',
        string="Workflow",
        required=True,
        index=True,
        ondelete='cascade',
        readonly=True,
    )
    res_model = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field='res_model',
        required=True,
        readonly=True,
    )
    res_model_label = fields.Char(string="Document Type", compute='_compute_res_model_label')
    record_name = fields.Char(string="Record", readonly=True)
    state = fields.Selection(
        selection=[
            ('running', "Running"),
            ('waiting', "Waiting"),
            ('done', "Completed"),
            ('failed', "Failed"),
            ('cancelled', "Cancelled"),
        ],
        string="Status",
        required=True,
        default='running',
        readonly=True,
    )
    next_step_id = fields.Many2one(
        comodel_name='workflow.studio.step',
        string="Next Step",
        ondelete='set null',
        readonly=True,
    )
    resume_at = fields.Datetime(string="Resumes On", readonly=True)
    wait_deadline = fields.Datetime(
        string="Time Limit",
        readonly=True,
        help="Time limit of the Wait until step the run is waiting on.",
    )
    parent_run_id = fields.Many2one(
        comodel_name='workflow.studio.run',
        string="Called By",
        index='btree_not_null',
        ondelete='set null',
        readonly=True,
    )
    date_start = fields.Datetime(string="Started On", default=fields.Datetime.now, readonly=True)
    date_end = fields.Datetime(string="Ended On", readonly=True)
    error_message = fields.Text(string="Error", readonly=True)
    caught_error = fields.Text(
        string="Last Caught Error",
        readonly=True,
        help="Last error handled by a Try / Catch step of this run.",
    )
    log_ids = fields.One2many(
        comodel_name='workflow.studio.run.log',
        inverse_name='run_id',
        string="Log",
        readonly=True,
    )

    _waiting_resume_at_idx = models.Index("(resume_at) WHERE state = 'waiting'")
    _open_record_idx = models.Index("(automation_id, res_id) WHERE state IN ('running', 'waiting')")
    _finished_date_end_idx = models.Index("(date_end) WHERE state IN ('done', 'cancelled')")

    @api.depends('res_model')
    def _compute_res_model_label(self):
        IrModel = self.env['ir.model'].sudo()
        for run in self:
            run.res_model_label = IrModel._get(run.res_model).name if run.res_model else False

    @api.depends('automation_id.name', 'record_name')
    def _compute_display_name(self):
        for run in self:
            run.display_name = f"{run.automation_id.name} / {run.record_name or run.res_id}"

    @api.autovacuum
    def _gc_finished_runs(self):
        """Delete completed and cancelled runs older than the retention period."""
        days = self.env['ir.config_parameter'].sudo().get_int(
            'workflow_automation_studio.run_retention_days', 90,
        )
        if days <= 0:
            return
        self.sudo().search([
            ('state', 'in', ('done', 'cancelled')),
            ('date_end', '<', fields.Datetime.now() - timedelta(days=days)),
        ], limit=CLEANUP_BATCH_SIZE).unlink()

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_open_record(self):
        self.ensure_one()
        record = self._workflow_get_record()
        if not record:
            raise UserError(self.env._("The record of this run no longer exists."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    # Workflow users only read runs: writing their fields (record, next step)
    # would let them run any step as superuser. These actions are the only
    # changes they can make, and they are checked against read access.

    def action_retry(self):
        self.check_access('read')
        runs = self.filtered(lambda r: r.state == 'failed').sudo()
        if not runs:
            raise UserError(self.env._("Only failed runs can be retried."))
        runs.write({'state': 'running', 'error_message': False, 'caught_error': False, 'date_end': False})
        runs._workflow_log_event(self.env._("Retried by %(user)s.", user=self.env.user.name))
        runs._workflow_execute()

    def action_resume_now(self):
        self.check_access('read')
        runs = self.filtered(lambda r: r.state == 'waiting').sudo()
        if not runs:
            raise UserError(self.env._("Only waiting runs can be resumed."))
        runs._workflow_log_event(self.env._("Resumed now by %(user)s.", user=self.env.user.name))
        # Runs on a "Wait until" step reach their time limit now: they take
        # the "Condition met" branch if it holds, "Timed out" otherwise.
        runs.filtered('wait_deadline').wait_deadline = fields.Datetime.now()
        runs._workflow_resume()

    def action_cancel(self):
        self.check_access('read')
        runs = self.filtered(lambda r: r.state in ('running', 'waiting', 'failed')).sudo()
        if not runs:
            raise UserError(self.env._("Only running, waiting or failed runs can be cancelled."))
        runs._workflow_cancel(self.env._("Cancelled by %(user)s.", user=self.env.user.name))

    # ------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------

    def _workflow_get_record(self):
        self.ensure_one()
        if self.res_model not in self.env:
            return None
        return self.env[self.res_model].browse(self.res_id).exists()

    def _workflow_get_call_chain(self):
        """Workflows of this run and of the runs that called it."""
        self.ensure_one()
        automations = self.env['base.automation']
        run = self
        while run and run.automation_id not in automations:
            automations |= run.automation_id
            run = run.parent_run_id
        return automations

    def _workflow_execute(self, raise_on_error=False):
        """Execute the runs from their next step until they pause or end.

        :param bool raise_on_error: let a step error propagate, which cancels
            the operation that triggered the workflow, instead of marking the
            run as failed
        """
        for run in self:
            if raise_on_error:
                run._workflow_execute_segment()
                continue
            current = {}
            try:
                with self.env.cr.savepoint():
                    run._workflow_execute_segment(current)
            # A step runs user-configured server actions, which can raise any
            # exception; the savepoint rolled the segment back, record why.
            except Exception as error:  # noqa: BLE001
                _logger.info(
                    "Workflow run %s (%s) failed at step %s",
                    run.id, run.automation_id.name, current.get('step'), exc_info=True,
                )
                run._workflow_fail(current.get('step'), error)

    def _workflow_execute_segment(self, current=None):
        """Execute steps until a pause, a stop or the end of the workflow.

        :param dict current: receives the step being executed, so that the
            caller can report which step failed
        """
        self.ensure_one()
        current = {} if current is None else current
        record = self._workflow_get_record()
        if not record:
            self._workflow_cancel(self.env._("The record of this run no longer exists."))
            return
        step = self.next_step_id
        while step:
            current['step'] = step
            if step.step_type == 'delay':
                self._workflow_pause(
                    step, step._workflow_get_next(), fields.Datetime.now() + step._workflow_get_duration(),
                )
                return
            if step.step_type == 'wait':
                step = self._workflow_execute_wait(step, record)
                if self.state == 'waiting':
                    return
                self.next_step_id = step
                continue
            message, step, stop = step._workflow_execute_on(self, record)
            self._workflow_log(current['step'], 'done', message)
            if stop:
                break
            self.next_step_id = step
        self.write({
            'state': 'done',
            'next_step_id': False,
            'resume_at': False,
            'wait_deadline': False,
            'date_end': fields.Datetime.now(),
        })

    def _workflow_execute_wait(self, step, record):
        """Check a "Wait until" step; pause the run when it must keep waiting.

        :return: the step to continue with
        """
        now = fields.Datetime.now()
        deadline = self.wait_deadline if self.next_step_id == step and self.wait_deadline else \
            now + step._workflow_get_duration()
        if step._workflow_check_condition(record):
            self._workflow_log(step, 'done', self.env._("Condition met."))
            self.wait_deadline = False
            return step._workflow_get_branch_start('yes') or step._workflow_get_next()
        if now >= deadline:
            self._workflow_log(step, 'done', self.env._("Time limit reached: Timed out branch."))
            self.wait_deadline = False
            return step._workflow_get_branch_start('no') or step._workflow_get_next()
        first_check = self.wait_deadline != deadline
        self.wait_deadline = deadline
        self._workflow_pause(step, step, min(now + WAIT_CHECK_INTERVAL, deadline), log=first_check)
        return step

    def _workflow_pause(self, step, next_step, resume_at, log=True):
        self.ensure_one()
        self.write({
            'state': 'waiting',
            'next_step_id': next_step.id,
            'resume_at': resume_at,
        })
        if log:
            if step.step_type == 'wait':
                message = self.env._(
                    "Waiting for the condition, for at most %(duration)s.", duration=step._workflow_get_duration_label(),
                )
            else:
                message = self.env._("Waiting %(duration)s.", duration=step._workflow_get_duration_label())
            self._workflow_log(step, 'waiting', message)
        self._workflow_trigger_cron(resume_at)

    def _workflow_queue(self):
        """Start these runs in the background, from the resume cron."""
        now = fields.Datetime.now()
        self.write({'state': 'waiting', 'resume_at': now})
        self._workflow_log_event(self.env._("Started with many other records: continues in the background."))
        self._workflow_trigger_cron(now)

    def _workflow_trigger_cron(self, at):
        cron = self.env.ref('workflow_automation_studio.ir_cron_workflow_studio_resume', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(at)

    def _workflow_resume(self):
        """Continue waiting runs."""
        runs = self.filtered(lambda r: r.state == 'waiting')
        runs.write({'state': 'running', 'resume_at': False})
        runs._workflow_execute()

    def _workflow_fail(self, step, error):
        self.ensure_one()
        message = str(error) or error.__class__.__name__
        self.write({
            'state': 'failed',
            'error_message': message,
            'date_end': fields.Datetime.now(),
        })
        self._workflow_log(step, 'failed', self.env._(
            "%(error)s Changes made since the run started or resumed were rolled back.",
            error=message,
        ))

    def _workflow_cancel(self, reason):
        if not self:
            return
        self.write({
            'state': 'cancelled',
            'resume_at': False,
            'wait_deadline': False,
            'date_end': fields.Datetime.now(),
        })
        self._workflow_log_event(reason)

    def _workflow_log(self, step, status, message):
        self.ensure_one()
        self.env['workflow.studio.run.log'].sudo().create({
            'run_id': self.id,
            'step_id': step.id if step else False,
            'step_name': step.display_name if step else False,
            'status': status,
            'message': message,
        })

    def _workflow_log_event(self, message):
        self.env['workflow.studio.run.log'].sudo().create([
            {'run_id': run.id, 'status': 'info', 'message': message} for run in self
        ])

    @api.model
    def _cron_resume_waiting_runs(self):
        """Resume the waiting runs that are due, committing after each run."""
        domain = [
            ('state', '=', 'waiting'),
            ('resume_at', '<=', fields.Datetime.now()),
            ('automation_id.active', '=', True),
        ]
        Cron = self.env['ir.cron']
        Cron._commit_progress(remaining=self.search_count(domain))
        for run in self.search(domain, order='resume_at, id', limit=RESUME_BATCH_SIZE):
            run._workflow_resume()
            if not Cron._commit_progress(1):
                break
