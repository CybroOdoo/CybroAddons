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
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

# Triggers that cannot start a workflow: "On UI change" fires on unsaved
# records, and "On deletion" leaves no record for later steps to work on.
WORKFLOW_UNSUPPORTED_TRIGGERS = ('on_change', 'on_unlink')

# Maximum number of steps a preview walks through, as a safety net.
PREVIEW_MAX_STEPS = 500

# Each run executes in its own savepoint, and many savepoints in a single
# transaction slow PostgreSQL down. Once this many runs started in the
# current transaction (an import, for instance), the next ones start in the
# background instead, where the cron commits them one by one.
SYNC_START_LIMIT = 50
SYNC_START_COUNTER = 'workflow_automation_studio.sync_starts'


class BaseAutomation(models.Model):
    """Turn an automation rule into a multi-step workflow.

    A workflow is a regular automation rule flagged with ``is_workflow``. It
    keeps every standard trigger, filter, webhook and time-based behaviour of
    ``base_automation``; its only server action is a hidden "Start Workflow"
    action that creates a ``workflow.studio.run`` for each triggering record.
    The run then executes the workflow steps.

    Inactive workflows flagged ``workflow_is_template`` are templates: they
    never run and are copied into new workflows from the template picker.
    """
    _inherit = 'base.automation'

    is_workflow = fields.Boolean(
        string="Is Workflow",
        help="Run the steps of a workflow instead of a flat list of actions.",
    )
    workflow_is_template = fields.Boolean(
        string="Workflow Template",
        copy=False,
        help="Templates never run; they are copied into new workflows.",
    )
    workflow_call_only = fields.Boolean(
        string="Called by Other Workflows Only",
        help="The trigger is ignored: the workflow only runs when a \"Call "
             "Workflow\" step of another workflow starts it, or when it is run "
             "on a record from the builder.",
    )
    workflow_step_ids = fields.One2many(
        comodel_name='workflow.studio.step',
        inverse_name='automation_id',
        string="Workflow Steps",
        copy=False,
    )
    workflow_run_ids = fields.One2many(
        comodel_name='workflow.studio.run',
        inverse_name='automation_id',
        string="Workflow Runs",
        copy=False,
    )
    workflow_run_count = fields.Integer(
        string="Runs",
        compute='_compute_workflow_run_counts',
    )
    workflow_failed_run_count = fields.Integer(
        string="Failed Runs",
        compute='_compute_workflow_run_counts',
    )
    workflow_allow_reentry = fields.Boolean(
        string="Allow Re-entry",
        help="Start a new run for a record even when that record already "
             "has a run in progress or waiting in this workflow.",
    )
    workflow_error_policy = fields.Selection(
        selection=[
            ('log', "Log the error and continue"),
            ('block', "Block the operation"),
        ],
        string="When a Step Fails",
        default='log',
        required=True,
        help="Log the error and continue: the change that triggered the "
             "workflow is kept, the run is marked as failed and can be "
             "retried.\n"
             "Block the operation: the triggering change is cancelled and the "
             "user sees the error, like a standard automation rule.\n"
             "Runs resumed in the background always log the error.",
    )

    def _compute_workflow_run_counts(self):
        Run = self.env['workflow.studio.run']
        counts = {}
        for automation, state, count in Run._read_group(
            [('automation_id', 'in', self.ids)], ['automation_id', 'state'], ['__count'],
        ):
            total, failed = counts.get(automation, (0, 0))
            counts[automation] = (total + count, failed + (count if state == 'failed' else 0))
        for automation in self:
            automation.workflow_run_count, automation.workflow_failed_run_count = counts.get(automation, (0, 0))

    @api.constrains('is_workflow', 'trigger')
    def _check_workflow_trigger(self):
        trigger_labels = dict(self._fields['trigger']._description_selection(self.env))
        for automation in self:
            if automation.is_workflow and automation.trigger in WORKFLOW_UNSUPPORTED_TRIGGERS:
                raise ValidationError(self.env._(
                    'The trigger "%(trigger)s" cannot start a workflow. '
                    'Choose another trigger for "%(workflow)s".',
                    trigger=trigger_labels.get(automation.trigger), workflow=automation.name,
                ))

    @api.model_create_multi
    def create(self, vals_list):
        automations = super().create(vals_list)
        automations.filtered('is_workflow')._workflow_sync_start_action()
        return automations

    def write(self, vals):
        if 'model_id' in vals:
            if self.filtered(lambda a: a.workflow_step_ids and a.model_id.id != vals['model_id']):
                raise UserError(self.env._(
                    "The model of a workflow cannot be changed once it has steps. "
                    "Duplicate a template or remove the steps first.",
                ))
            self.filtered('is_workflow').action_server_ids.filtered(
                lambda a: a.state == 'workflow_studio' and a.model_id.id != vals['model_id']
            ).unlink()
        res = super().write(vals)
        if {'is_workflow', 'model_id'} & vals.keys():
            self.filtered('is_workflow')._workflow_sync_start_action()
        return res

    def copy(self, default=None):
        new_automations = super().copy(default)
        for automation, new_automation in zip(self, new_automations):
            if automation.is_workflow:
                # The core copies the rule actions with a "(copy)" suffix.
                start_actions = new_automation.action_server_ids.filtered(
                    lambda a: a.state == 'workflow_studio'
                )
                start_actions.name = self.env._("Start workflow")
                automation._workflow_copy_steps(new_automation)
        return new_automations

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_view_workflow_runs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'workflow_automation_studio.workflow_studio_run_action'
        )
        action['domain'] = [('automation_id', '=', self.id)]
        action['context'] = {
            'search_default_filter_failed': bool(self.env.context.get('workflow_failed_only')),
        }
        return action

    def action_workflow_use_template(self):
        """Create a new, active workflow from this template and open it."""
        self.ensure_one()
        if not self.workflow_is_template:
            raise UserError(self.env._("Only templates can be used to create workflows."))
        workflow = self.copy({'name': self.name, 'active': True})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'base.automation',
            'res_id': workflow.id,
            'views': [(self.env.ref('base_automation.view_base_automation_form').id, 'form')],
            'target': 'current',
        }

    # ------------------------------------------------------------
    # Builder API (called by the flow builder widget)
    # ------------------------------------------------------------

    def workflow_get_tree(self):
        """Return the workflow steps as nested lists, as drawn by the builder.

        :return: dict with the main ``steps`` list; container steps (If / Else,
            Switch, Wait until, Loop) carry a ``branches`` list, each branch
            having a ``key``, a ``label`` and its own ``steps``
        """
        self.ensure_one()
        self.check_access('read')
        steps = self.workflow_step_ids.sorted(lambda s: (s.sequence, s.id))
        children = steps.grouped(lambda s: s._workflow_get_location())

        def serialize(steps):
            result = []
            for step in steps:
                data = step._workflow_get_card_data()
                data['branches'] = [
                    {**branch, 'steps': serialize(children.get(
                        (step.id, branch['branch'], branch['case_id']), [],
                    ))}
                    for branch in step._workflow_get_branches()
                ]
                result.append(data)
            return result

        return {
            'model': self.model_name,
            'model_id': self.model_id.id,
            'steps': serialize(children.get((False, False, False), [])),
        }

    def workflow_add_step(self, step_type, parent_id=False, branch=False, case_id=False, index=None, action_id=False):
        """Insert a new step in the workflow.

        :param str step_type: one of the ``workflow.studio.step`` step types
        :param int parent_id: the container step owning the branch, if any
        :param str branch: branch of ``parent_id`` holding the new step
        :param int case_id: the switch case, when ``branch`` is ``'case'``
        :param int index: position among the sibling steps; appended if omitted
        :param int action_id: server action of an action step
        :return: id of the new step
        """
        self.ensure_one()
        self.check_access('write')
        vals = {
            'automation_id': self.id,
            'step_type': step_type,
            'parent_id': parent_id or False,
            'branch': branch if parent_id else False,
            'case_id': case_id if parent_id and branch == 'case' else False,
        }
        if step_type == 'action':
            action = self.env['ir.actions.server'].browse(action_id).exists()
            if not action or action.workflow_automation_id != self:
                raise UserError(self.env._("The action of this step could not be found."))
            vals['action_id'] = action.id
        step = self.env['workflow.studio.step'].create(vals)
        if index is not None:
            step.workflow_move_to(index)
        return step.id

    def workflow_simulate(self, res_id):
        """Preview the path a record would take through the workflow.

        Conditions are evaluated against the record. Actions are not executed
        and delays are not waited for, so no data is changed.

        :param int res_id: id of a record of the workflow model
        :return: dict with the record name and the list of visited steps
            (``step_id``, ``status``, ``message``) in path order
        """
        self.ensure_one()
        self.check_access('read')
        record = self._workflow_browse_record(res_id)
        path = []
        step = self._workflow_get_first_step()
        while step and len(path) < PREVIEW_MAX_STEPS:
            entries, step = step._workflow_simulate_on(record)
            path.extend(entries)
        return {'record_name': record.display_name, 'path': path}

    def workflow_run_on_record(self, res_id):
        """Start a real run of this workflow on one record, from the builder.

        :param int res_id: id of a record of the workflow model
        :return: id of the new run
        """
        self.ensure_one()
        self.check_access('write')
        record = self._workflow_browse_record(res_id)
        runs = self._workflow_start(record, raise_if_busy=True)
        return runs.id

    # ------------------------------------------------------------
    # Business methods
    # ------------------------------------------------------------

    def _workflow_browse_record(self, res_id):
        self.ensure_one()
        record = self.env[self.model_name].browse(res_id).exists()
        if not record:
            raise UserError(self.env._("The selected record no longer exists."))
        return record

    def _workflow_get_first_step(self):
        self.ensure_one()
        return self.workflow_step_ids.filtered(lambda s: not s.parent_id).sorted(
            lambda s: (s.sequence, s.id)
        )[:1]

    def _workflow_sync_start_action(self):
        """Give each workflow exactly one "Start Workflow" action, targeting
        the workflow model."""
        to_create = []
        for automation in self:
            start_actions = automation.action_server_ids.filtered(lambda a: a.state == 'workflow_studio')
            valid = start_actions.filtered(lambda a: a.model_id == automation.model_id)[:1]
            (start_actions - valid).unlink()
            if not valid and automation.model_id:
                to_create.append({
                    'name': self.env._("Start workflow"),
                    'state': 'workflow_studio',
                    'usage': 'base_automation',
                    'model_id': automation.model_id.id,
                    'base_automation_id': automation.id,
                })
        if to_create:
            self.env['ir.actions.server'].create(to_create)

    def _workflow_copy_steps(self, new_automation):
        """Duplicate the step tree of ``self`` into ``new_automation``."""
        self.ensure_one()
        step_map = {}
        case_map = {}
        # Sorting by depth copies every container before the steps it holds.
        for step in self.workflow_step_ids.sorted(lambda s: (s._workflow_get_depth(), s.sequence, s.id)):
            # Names are passed explicitly: copy() would add a "(copy)" suffix.
            new_action = step.action_id.copy({
                'name': step.action_id.name,
                'workflow_automation_id': new_automation.id,
            }) if step.action_id else False
            new_step = step.copy({
                'name': step.name,
                'automation_id': new_automation.id,
                'parent_id': step_map[step.parent_id].id if step.parent_id else False,
                'case_id': case_map[step.case_id].id if step.case_id else False,
                'action_id': new_action.id if new_action else False,
            })
            step_map[step] = new_step
            for case, new_case in zip(step.case_ids, new_step.case_ids):
                case_map[case] = new_case

    def _workflow_start(self, records, parent_run=None, raise_if_busy=False):
        """Start one run of this workflow per record.

        Called by the "Start Workflow" server action, i.e. by the standard
        automation rule machinery with the records that passed the rule's
        trigger and filters, by a "Call workflow" step, or from the builder.

        :param records: records of the workflow model
        :param parent_run: the run of the calling workflow, if any
        :param bool raise_if_busy: raise instead of skipping records that
            already have a run in progress
        :return: the new runs
        """
        self.ensure_one()
        Run = self.env['workflow.studio.run'].sudo()
        if self.workflow_is_template or not records:
            return Run
        if not self.workflow_allow_reentry:
            busy_ids = set(Run.search([
                ('automation_id', '=', self.id),
                ('res_id', 'in', records.ids),
                ('state', 'in', ('running', 'waiting')),
            ]).mapped('res_id'))
            if busy_ids and raise_if_busy:
                raise UserError(self.env._(
                    "This record already has a run in progress in this workflow. "
                    "Cancel it or allow re-entry in the workflow settings.",
                ))
            records = records.filtered(lambda r: r.id not in busy_ids)
        first_step = self._workflow_get_first_step()
        if not records or not first_step:
            return Run
        runs = Run.create([{
            'automation_id': self.id,
            'res_model': record._name,
            'res_id': record.id,
            'record_name': record.display_name,
            'parent_run_id': parent_run.id if parent_run else False,
            'next_step_id': first_step.id,
        } for record in records])
        if self.workflow_error_policy == 'block':
            # No savepoint here: an error cancels the whole operation.
            runs._workflow_execute(raise_on_error=True)
        else:
            # Cleared at the end of the transaction, unlike precommit data.
            transaction_data = self.env.cr.postcommit.data
            started = transaction_data.get(SYNC_START_COUNTER, 0)
            if started + len(runs) > SYNC_START_LIMIT:
                runs._workflow_queue()
            else:
                transaction_data[SYNC_START_COUNTER] = started + len(runs)
                runs._workflow_execute()
        return runs
