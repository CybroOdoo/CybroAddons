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

from dateutil.relativedelta import relativedelta
from psycopg2 import OperationalError

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.sql import escape_like_value
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)

DELAY_UNITS = {
    'minutes': lambda amount: relativedelta(minutes=amount),
    'hours': lambda amount: relativedelta(hours=amount),
    'days': lambda amount: relativedelta(days=amount),
    'weeks': lambda amount: relativedelta(weeks=amount),
    'months': lambda amount: relativedelta(months=amount),
}

# Branches a container step can hold, by step type.
BRANCHES_BY_TYPE = {
    'condition': {'yes', 'no'},
    'wait': {'yes', 'no'},
    'switch': {'case', 'otherwise'},
    'loop': {'body'},
    'search': {'body', 'no'},
    'try': {'try', 'catch'},
}

# Branches executed at once by their container step, which then decides how the
# run continues. The steps of other branches are executed by the run itself.
NESTED_BRANCHES = ('body', 'try')

# Steps that pause a run; they cannot be repeated inside a loop.
PAUSING_STEP_TYPES = ('delay', 'wait')

# Errors raised when a user-written filter cannot be evaluated.
DOMAIN_ERRORS = (SyntaxError, TypeError, ValueError, NameError, KeyError, AttributeError)


class WorkflowStudioStep(models.Model):
    """One step of a workflow.

    Steps form a tree. The steps without ``parent_id`` are the main path, in
    ``sequence`` order. A container step (If / Else, Wait until, Switch,
    Loop, Find records, Try / Catch) owns ordered lists of child steps, one
    per branch. When a branch is finished, the run continues with the step
    following its container; the end of a loop body goes back to the loop
    for its next record.
    """
    _name = 'workflow.studio.step'
    _description = "Workflow Step"
    _order = 'sequence, id'

    automation_id = fields.Many2one(
        comodel_name='base.automation',
        string="Workflow",
        required=True,
        index=True,
        ondelete='cascade',
        domain=[('is_workflow', '=', True)],
    )
    model_id = fields.Many2one(
        comodel_name='ir.model',
        string="Model",
        compute='_compute_model_id',
        store=True,
        recursive=True,
        help="Model of the records this step works on: the workflow model, or "
             "the model of the records gone through inside a loop or a search.",
    )
    model_name = fields.Char(related='model_id.model', string="Model Name")
    name = fields.Char(
        string="Name",
        help="Short label shown on the step card, e.g. \"Amount above 1,000?\".",
    )
    step_type = fields.Selection(
        selection=[
            ('action', "Action"),
            ('condition', "If / Else"),
            ('switch', "Switch"),
            ('delay', "Delay"),
            ('wait', "Wait Until"),
            ('loop', "Loop"),
            ('search', "Find Records"),
            ('try', "Try / Catch"),
            ('call', "Call Workflow"),
            ('stop', "Stop"),
        ],
        string="Type",
        required=True,
        default='action',
    )
    sequence = fields.Integer(default=10)
    parent_id = fields.Many2one(
        comodel_name='workflow.studio.step',
        string="Container Step",
        index='btree_not_null',
        ondelete='cascade',
    )
    branch = fields.Selection(
        selection=[
            ('yes', "Yes"),
            ('no', "No"),
            ('case', "Case"),
            ('otherwise', "Otherwise"),
            ('body', "Loop Body"),
            ('try', "Try"),
            ('catch', "Catch"),
        ],
        string="Branch",
    )
    case_id = fields.Many2one(
        comodel_name='workflow.studio.step.case',
        string="Case",
        index='btree_not_null',
        ondelete='cascade',
    )
    child_ids = fields.One2many(
        comodel_name='workflow.studio.step',
        inverse_name='parent_id',
        string="Branch Steps",
    )
    case_ids = fields.One2many(
        comodel_name='workflow.studio.step.case',
        inverse_name='step_id',
        string="Cases",
        copy=True,
    )
    # Action
    action_id = fields.Many2one(
        comodel_name='ir.actions.server',
        string="Server Action",
        ondelete='set null',
        domain=[('usage', '=', 'workflow_studio')],
    )
    # If / Else and Wait until
    condition_domain = fields.Char(
        string="Condition",
        default='[]',
        help="Records matching this filter follow the first branch.",
    )
    # Delay, and the timeout of Wait until
    delay_amount = fields.Integer(string="Duration", default=1)
    delay_unit = fields.Selection(
        selection=[
            ('minutes', "Minutes"),
            ('hours', "Hours"),
            ('days', "Days"),
            ('weeks', "Weeks"),
            ('months', "Months"),
        ],
        string="Unit",
        default='days',
        required=True,
    )
    # Loop
    loop_field_id = fields.Many2one(
        comodel_name='ir.model.fields',
        string="Related Records",
        ondelete='cascade',
        domain="[('model_id', '=', model_id), ('ttype', 'in', ('one2many', 'many2many'))]",
        help="One2many or many2many field whose records the loop goes through.",
    )
    loop_model_name = fields.Char(related='loop_field_id.relation', string="Loop Model")
    loop_domain = fields.Char(
        string="Only Records Matching",
        default='[]',
    )
    loop_limit = fields.Integer(
        string="Maximum Records",
        default=500,
        help="Records beyond this number are skipped, to protect the server.",
    )
    # Find records
    search_model_id = fields.Many2one(
        comodel_name='ir.model',
        string="Records to Find",
        ondelete='cascade',
        domain=[('transient', '=', False), ('abstract', '=', False)],
        help="Type of the records to search for.",
    )
    search_model_name = fields.Char(related='search_model_id.model', string="Searched Model")
    search_link_field_id = fields.Many2one(
        comodel_name='ir.model.fields',
        string="Linked Through",
        ondelete='cascade',
        domain="[('model_id', '=', search_model_id), ('ttype', '=', 'many2one'), ('relation', '=', model_name)]",
        help="Optional. Only find records whose field points to the record of "
             "this step, e.g. the invoices of the customer.",
    )
    search_match_field_id = fields.Many2one(
        comodel_name='ir.model.fields',
        string="Same Value In",
        ondelete='cascade',
        domain="[('model_id', '=', search_model_id), ('store', '=', True), "
               "('ttype', 'in', ('char', 'many2one', 'selection', 'integer', 'date'))]",
        help="Optional. Only find records with the same value in this field as "
             "the record of this step, e.g. the same email address. Nothing is "
             "found when the record has no value.",
    )
    search_skip_self = fields.Boolean(
        string="Skip This Record",
        default=True,
        help="Never find the record of this step itself.",
    )
    search_domain = fields.Char(
        string="Find Records Matching",
        default='[]',
        help="Besides the usual variables, \"record\" is the record of this "
             "step, e.g. [('email', '=', record.email)].",
    )
    # Call workflow
    called_automation_id = fields.Many2one(
        comodel_name='base.automation',
        string="Workflow to Call",
        ondelete='set null',
        domain="[('is_workflow', '=', True), ('workflow_is_template', '=', False), "
               "('model_id', '=', model_id), ('id', '!=', automation_id)]",
    )

    _duration_positive = models.Constraint(
        "CHECK (step_type NOT IN ('delay', 'wait') OR delay_amount > 0)",
        "The duration of a delay or a wait must be positive.",
    )
    _loop_limit_positive = models.Constraint(
        "CHECK (step_type NOT IN ('loop', 'search') OR loop_limit > 0)",
        "The maximum number of records must be positive.",
    )
    _branch_with_parent = models.Constraint(
        "CHECK ((parent_id IS NULL) = (branch IS NULL))",
        "A step inside a container step must belong to one of its branches.",
    )
    _case_with_case_branch = models.Constraint(
        "CHECK ((branch = 'case' AND case_id IS NOT NULL) "
        "OR (branch IS DISTINCT FROM 'case' AND case_id IS NULL))",
        "A step in a switch case must reference that case.",
    )

    @api.depends('automation_id.model_id', 'parent_id.model_id', 'parent_id.step_type',
                 'parent_id.loop_field_id.relation', 'parent_id.search_model_id', 'branch')
    def _compute_model_id(self):
        IrModel = self.env['ir.model']
        for step in self:
            parent = step.parent_id
            if parent and parent.step_type == 'loop' and step.branch == 'body':
                relation = parent.loop_field_id.relation
                step.model_id = IrModel._get(relation) if relation else False
            elif parent and parent.step_type == 'search' and step.branch == 'body':
                step.model_id = parent.search_model_id
            elif parent:
                step.model_id = parent.model_id
            else:
                step.model_id = step.automation_id.model_id

    @api.depends('step_type', 'name', 'action_id.name', 'delay_amount', 'delay_unit',
                 'called_automation_id.name', 'loop_field_id.field_description', 'search_model_id.name')
    def _compute_display_name(self):
        type_labels = dict(self._fields['step_type']._description_selection(self.env))
        for step in self:
            match step.step_type:
                case 'action':
                    name = step.sudo().action_id.name or step.name
                case 'delay':
                    name = self.env._("Wait %(duration)s", duration=step._workflow_get_duration_label())
                case 'call':
                    called_name = step.sudo().called_automation_id.name
                    name = called_name and self.env._("Call: %(workflow)s", workflow=called_name)
                case 'loop':
                    field_label = step.sudo().loop_field_id.field_description
                    name = step.name or (field_label and self.env._("For each: %(field)s", field=field_label))
                case 'search':
                    model_label = step.sudo().search_model_id.name
                    name = step.name or (model_label and self.env._("Find: %(model)s", model=model_label))
                case 'stop':
                    name = None
                case _:
                    name = step.name
            step.display_name = name or type_labels.get(step.step_type, '')

    @api.constrains('parent_id', 'branch', 'case_id', 'automation_id')
    def _check_parent(self):
        for step in self.filtered('parent_id'):
            parent = step.parent_id
            if parent.automation_id != step.automation_id:
                raise ValidationError(self.env._("A step and its container must belong to the same workflow."))
            if step.branch not in BRANCHES_BY_TYPE.get(parent.step_type, set()):
                raise ValidationError(self.env._(
                    "The step \"%(step)s\" is placed in a branch that \"%(container)s\" does not have.",
                    step=step.display_name, container=parent.display_name,
                ))
            if step.case_id and step.case_id.step_id != parent:
                raise ValidationError(self.env._("A step in a switch case must belong to that switch."))
        if self._has_cycle():
            raise ValidationError(self.env._("A step cannot be placed inside itself."))

    @api.constrains('step_type', 'child_ids', 'parent_id', 'branch')
    def _check_children(self):
        for step in self:
            if step.child_ids and step.step_type not in BRANCHES_BY_TYPE:
                raise ValidationError(self.env._(
                    "\"%(step)s\" cannot contain other steps.", step=step.display_name,
                ))
            if step.step_type in PAUSING_STEP_TYPES and step._workflow_is_nested():
                raise ValidationError(self.env._(
                    "Delay and Wait until steps cannot be placed inside a Loop, a Find "
                    "records step or a Try branch: these run all their steps at once.",
                ))

    @api.constrains('action_id', 'model_id')
    def _check_action(self):
        for step in self.filtered('action_id'):
            action = step.sudo().action_id
            if action.workflow_automation_id != step.automation_id:
                raise ValidationError(self.env._("The action of a step must belong to the same workflow."))
            if action.model_id != step.model_id:
                raise ValidationError(self.env._(
                    "The action \"%(action)s\" must work on the model %(model)s.",
                    action=action.name, model=step.model_id.name,
                ))

    @api.constrains('loop_field_id', 'search_model_id')
    def _check_nested_actions(self):
        # Changing the records a step goes through changes the model of its
        # nested steps, whose actions must still fit.
        self._workflow_get_descendants()._check_action()

    @api.constrains('condition_domain', 'loop_domain', 'loop_field_id', 'model_id', 'step_type',
                    'search_model_id', 'search_link_field_id', 'search_match_field_id', 'search_domain')
    def _check_filters(self):
        for step in self:
            if step.step_type == 'search' and step.search_model_id and step.model_id:
                link_field = step.search_link_field_id
                if link_field and (
                    link_field.model_id != step.search_model_id
                    or link_field.ttype != 'many2one'
                    or link_field.relation != step.model_id.model
                ):
                    raise ValidationError(self.env._(
                        "The field \"%(field)s\" does not link %(found)s to %(model)s.",
                        field=link_field.field_description, found=step.search_model_id.name, model=step.model_id.name,
                    ))
                match_field = step.search_match_field_id
                if match_field:
                    own_field = self.env[step.model_id.model]._fields.get(match_field.name)
                    if match_field.model_id != step.search_model_id or not own_field \
                            or own_field.type != match_field.ttype \
                            or (own_field.relational and own_field.comodel_name != match_field.relation):
                        raise ValidationError(self.env._(
                            "%(model)s has no field like \"%(field)s\" to compare with.",
                            model=step.model_id.name, field=match_field.field_description,
                        ))
                step._workflow_validate_domain(
                    step.search_domain, step.search_model_id.model, record=self.env[step.model_id.model],
                )
            if step.step_type in ('condition', 'wait'):
                step._workflow_validate_domain(step.condition_domain, step.model_name)
            if step.step_type == 'loop':
                if step.loop_field_id and step.loop_field_id.model_id != step.model_id:
                    raise ValidationError(self.env._(
                        "The loop \"%(step)s\" must go through a field of the model %(model)s.",
                        step=step.display_name, model=step.model_id.name,
                    ))
                if step.loop_field_id:
                    step._workflow_validate_domain(step.loop_domain, step.loop_field_id.relation)

    @api.constrains('called_automation_id', 'model_id')
    def _check_called_workflow(self):
        for step in self.filtered('called_automation_id'):
            called = step.sudo().called_automation_id
            if called == step.automation_id:
                raise ValidationError(self.env._("A workflow cannot call itself."))
            if not called.is_workflow or called.workflow_is_template:
                raise ValidationError(self.env._("Only workflows can be called by a step."))
            if called.model_id != step.model_id:
                raise ValidationError(self.env._(
                    "The workflow \"%(workflow)s\" must work on the model %(model)s.",
                    workflow=called.name, model=step.model_id.name,
                ))

    def unlink(self):
        steps = self | self._workflow_get_descendants()
        self.env['workflow.studio.run'].sudo().search([
            ('next_step_id', 'in', steps.ids),
            ('state', 'in', ('running', 'waiting', 'failed')),
        ])._workflow_cancel(self.env._("The next step of this run was deleted from the workflow."))
        actions = steps.sudo().action_id
        res = super(WorkflowStudioStep, steps).unlink()
        actions.unlink()
        return res

    # ------------------------------------------------------------
    # Builder API (called by the flow builder widget)
    # ------------------------------------------------------------

    def workflow_move_to(self, index):
        """Place this step at ``index`` among its sibling steps.

        :param int index: target position, clamped to the sibling list
        """
        self.ensure_one()
        self.check_access('write')
        siblings = list(self._workflow_get_siblings() - self)
        siblings.insert(max(0, min(int(index), len(siblings))), self)
        for position, step in enumerate(siblings, start=1):
            if step.sequence != position * 10:
                step.sequence = position * 10

    def workflow_move(self, offset):
        """Move this step up (``-1``) or down (``1``) among its siblings."""
        self.ensure_one()
        position = list(self._workflow_get_siblings()).index(self)
        self.workflow_move_to(position + int(offset))

    # ------------------------------------------------------------
    # Tree helpers
    # ------------------------------------------------------------

    def _workflow_get_location(self):
        """Key identifying the list of steps this step belongs to."""
        self.ensure_one()
        return self.parent_id.id, self.branch, self.case_id.id

    def _workflow_get_siblings(self):
        """Steps of the same list (main path or branch), in execution order."""
        self.ensure_one()
        location = self._workflow_get_location()
        return self.automation_id.workflow_step_ids.filtered(
            lambda s: s._workflow_get_location() == location
        ).sorted(lambda s: (s.sequence, s.id))

    def _workflow_get_descendants(self):
        descendants = self.child_ids
        if descendants:
            descendants |= descendants._workflow_get_descendants()
        return descendants

    def _workflow_get_depth(self):
        self.ensure_one()
        depth, step = 0, self
        while step.parent_id:
            depth, step = depth + 1, step.parent_id
        return depth

    def _workflow_is_nested(self):
        """Whether this step runs at once inside a container step."""
        self.ensure_one()
        step = self
        while step.parent_id:
            if step.branch in NESTED_BRANCHES:
                return True
            step = step.parent_id
        return False

    def _workflow_get_branch_start(self, branch, case=None):
        """First step of a branch of this container step."""
        self.ensure_one()
        case = case or self.env['workflow.studio.step.case']
        return self.child_ids.filtered(
            lambda s: s.branch == branch and s.case_id == case
        ).sorted(lambda s: (s.sequence, s.id))[:1]

    def _workflow_get_next(self):
        """Step that runs after this one.

        The next sibling if there is one. Otherwise the step following the
        container of this branch, except at the end of a nested branch, which
        returns nothing: its container decides how the run continues.
        """
        self.ensure_one()
        siblings = list(self._workflow_get_siblings())
        position = siblings.index(self)
        if position + 1 < len(siblings):
            return siblings[position + 1]
        if self.parent_id and self.branch not in NESTED_BRANCHES:
            return self.parent_id._workflow_get_next()
        return self.browse()

    def _workflow_get_branches(self):
        """Branches of this step, as displayed by the builder."""
        self.ensure_one()
        def branch(key, label, case_id=False, model=None):
            return {
                'branch': key,
                'case_id': case_id,
                'label': label,
                'model_id': (model or self.model_id).id,
            }
        match self.step_type:
            case 'condition':
                return [branch('yes', self.env._("Yes")), branch('no', self.env._("No"))]
            case 'wait':
                return [branch('yes', self.env._("Condition met")), branch('no', self.env._("Timed out"))]
            case 'switch':
                return [
                    *(branch('case', case.name, case.id) for case in self.case_ids),
                    branch('otherwise', self.env._("Otherwise")),
                ]
            case 'loop':
                relation = self.loop_field_id.relation
                model = self.env['ir.model']._get(relation) if relation else self.env['ir.model']
                field_label = self.sudo().loop_field_id.field_description
                label = self.env._("For each: %(field)s", field=field_label) if field_label \
                    else self.env._("For each record")
                return [branch('body', label, model=model)]
            case 'search':
                return [
                    branch('body', self.env._("For each record found"), model=self.search_model_id),
                    branch('no', self.env._("None found")),
                ]
            case 'try':
                return [branch('try', self.env._("Try")), branch('catch', self.env._("If it fails"))]
        return []

    # ------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------

    def _workflow_validate_domain(self, domain_str, model_name, record=None):
        try:
            domain = self._workflow_eval_domain(domain_str, record)
            if model_name:
                domain.validate(self.env[model_name])
        except DOMAIN_ERRORS as error:
            raise ValidationError(self.env._(
                "The filter of step \"%(step)s\" is not valid: %(error)s",
                step=self.display_name, error=error,
            )) from error

    def _workflow_eval_domain(self, domain_str, record=None):
        eval_context = self.automation_id._get_eval_context()
        if record is not None:
            eval_context['record'] = record
        return Domain(safe_eval(domain_str or '[]', eval_context))

    def _workflow_check_condition(self, record):
        """Whether ``record`` matches the condition of this step."""
        self.ensure_one()
        return bool(record.filtered_domain(self._workflow_eval_domain(self.condition_domain)))

    def _workflow_get_duration_label(self):
        """The duration of a Delay or Wait until step, e.g. "1 day", "3 weeks"."""
        self.ensure_one()
        _ = self.env._
        labels = {
            'minutes': (_("%(amount)s minute"), _("%(amount)s minutes")),
            'hours': (_("%(amount)s hour"), _("%(amount)s hours")),
            'days': (_("%(amount)s day"), _("%(amount)s days")),
            'weeks': (_("%(amount)s week"), _("%(amount)s weeks")),
            'months': (_("%(amount)s month"), _("%(amount)s months")),
        }
        singular, plural = labels[self.delay_unit]
        return (singular if self.delay_amount == 1 else plural) % {'amount': self.delay_amount}

    def _workflow_get_duration(self):
        self.ensure_one()
        return DELAY_UNITS[self.delay_unit](self.delay_amount)

    def _workflow_match_case(self, record):
        """The first case of this switch matching ``record``, if any."""
        self.ensure_one()
        for case in self.case_ids:
            if record.filtered_domain(self._workflow_eval_domain(case.domain)):
                return case
        return self.env['workflow.studio.step.case']

    def _workflow_get_loop_records(self, record):
        self.ensure_one()
        items = record[self.loop_field_id.name].filtered_domain(self._workflow_eval_domain(self.loop_domain))
        return items[:self.loop_limit], len(items) > self.loop_limit

    def _workflow_search_records(self, record):
        """Records found by this step for ``record``, and whether the maximum
        number of records left some out."""
        self.ensure_one()
        domain = self._workflow_eval_domain(self.search_domain, record)
        if self.search_link_field_id:
            domain &= Domain(self.search_link_field_id.name, '=', record.id)
        match_field = self.search_match_field_id
        if match_field:
            value = record[match_field.name]
            if match_field.ttype == 'char':
                value = (value or '').strip()
                domain &= Domain(match_field.name, '=ilike', escape_like_value(value)) if value else Domain.FALSE
            elif not value and match_field.ttype != 'integer':
                domain = Domain.FALSE
            else:
                domain &= Domain(match_field.name, '=', value.id if match_field.ttype == 'many2one' else value)
        if self.search_skip_self and record._name == self.search_model_id.model:
            domain &= Domain('id', '!=', record.id)
        found = record.env[self.search_model_id.model].search(domain, limit=self.loop_limit + 1)
        return found[:self.loop_limit], len(found) > self.loop_limit

    def _workflow_execute_branch(self, branch, run, record, current=None):
        """Execute a nested branch of this step on ``record``.

        :param dict current: receives the step being executed
        :return: whether a Stop step ended the run
        """
        step = self._workflow_get_branch_start(branch)
        while step:
            if current is not None:
                current['step'] = step
            __, step, stop = step._workflow_execute_on(run, record)
            if stop:
                return True
        return False

    def _workflow_execute_on(self, run, record):
        """Execute this step on ``record`` for ``run``.

        Delay and Wait until steps are handled by the run, which pauses.

        :return: tuple ``(message, next_step, stop)``; ``stop`` ends the run
        """
        self.ensure_one()
        match self.step_type:
            case 'action':
                action = self.sudo().action_id
                if not action:
                    raise UserError(self.env._(
                        "The action step \"%(step)s\" has no action configured.", step=self.display_name,
                    ))
                action.with_context(
                    active_model=record._name, active_id=record.id, active_ids=record.ids,
                    workflow_error=run.caught_error or False,
                ).run()
                return self.env._("Action done."), self._workflow_get_next(), False
            case 'condition':
                if self._workflow_check_condition(record):
                    next_step = self._workflow_get_branch_start('yes') or self._workflow_get_next()
                    return self.env._("Condition met: Yes branch."), next_step, False
                next_step = self._workflow_get_branch_start('no') or self._workflow_get_next()
                return self.env._("Condition not met: No branch."), next_step, False
            case 'switch':
                case = self._workflow_match_case(record)
                if case:
                    next_step = self._workflow_get_branch_start('case', case) or self._workflow_get_next()
                    return self.env._("Matched case \"%(case)s\".", case=case.name), next_step, False
                next_step = self._workflow_get_branch_start('otherwise') or self._workflow_get_next()
                return self.env._("No case matched: Otherwise branch."), next_step, False
            case 'loop':
                return self._workflow_execute_loop(run, record)
            case 'search':
                return self._workflow_execute_search(run, record)
            case 'try':
                return self._workflow_execute_try(run, record)
            case 'call':
                return self._workflow_execute_call(run, record)
            case 'stop':
                return self.env._("Stopped by a Stop step."), self.browse(), True
        raise UserError(self.env._(
            "The step \"%(step)s\" cannot run here.", step=self.display_name,
        ))

    def _workflow_execute_loop(self, run, record):
        self.ensure_one()
        if not self.loop_field_id:
            raise UserError(self.env._("The loop \"%(step)s\" has no field configured.", step=self.display_name))
        items, truncated = self._workflow_get_loop_records(record)
        for item in items:
            if self._workflow_execute_branch('body', run, item):
                return self.env._("Stopped inside the loop."), self.browse(), True
        if truncated:
            message = self.env._(
                "Ran for the first %(count)s records; the others were skipped.", count=len(items),
            )
        else:
            message = self.env._("Ran for %(count)s records.", count=len(items))
        return message, self._workflow_get_next(), False

    def _workflow_execute_search(self, run, record):
        self.ensure_one()
        if not self.search_model_id:
            raise UserError(self.env._("The step \"%(step)s\" has no records to find.", step=self.display_name))
        items, truncated = self._workflow_search_records(record)
        if not items:
            next_step = self._workflow_get_branch_start('no') or self._workflow_get_next()
            return self.env._("No record found."), next_step, False
        for item in items:
            if self._workflow_execute_branch('body', run, item):
                return self.env._("Stopped while going through the records found."), self.browse(), True
        if truncated:
            message = self.env._(
                "Ran for the first %(count)s records found; the others were skipped.", count=len(items),
            )
        else:
            message = self.env._("Found and ran for %(count)s records.", count=len(items))
        return message, self._workflow_get_next(), False

    def _workflow_execute_try(self, run, record):
        """Run the Try branch in a savepoint; on error, undo it and follow the
        Catch branch, whose actions can read the error as ``workflow_error``."""
        self.ensure_one()
        current = {}
        try:
            with self.env.cr.savepoint():
                stopped = self._workflow_execute_branch('try', run, record, current)
        except OperationalError:
            # Serialization failures and lost connections are not step errors.
            raise
        # A step runs user-configured server actions, which can raise any
        # exception; the savepoint rolled the branch back.
        except Exception as error:  # noqa: BLE001
            failed_step = current.get('step') or self
            _logger.info("Workflow run %s: error caught at step %s", run.id, failed_step, exc_info=True)
            run.caught_error = str(error) or error.__class__.__name__
            message = self.env._(
                "\"%(step)s\" failed: %(error)s The changes of the Try branch were undone.",
                step=failed_step.display_name, error=run.caught_error,
            )
            return message, self._workflow_get_branch_start('catch') or self._workflow_get_next(), False
        if stopped:
            return self.env._("Stopped inside the Try branch."), self.browse(), True
        return self.env._("Try branch done without error."), self._workflow_get_next(), False

    def _workflow_execute_call(self, run, record):
        self.ensure_one()
        called = self.sudo().called_automation_id
        if not called:
            raise UserError(self.env._("The step \"%(step)s\" has no workflow to call.", step=self.display_name))
        if called in run._workflow_get_call_chain():
            raise UserError(self.env._(
                "Circular call: \"%(workflow)s\" is already running in this chain of workflows.",
                workflow=called.name,
            ))
        if not called.active:
            return self.env._("\"%(workflow)s\" is archived: not called.", workflow=called.name), \
                self._workflow_get_next(), False
        new_runs = called._workflow_start(record, parent_run=run)
        if new_runs:
            message = self.env._("Started \"%(workflow)s\".", workflow=called.name)
        else:
            message = self.env._(
                "\"%(workflow)s\" not started: the record already has a run in progress there.",
                workflow=called.name,
            )
        return message, self._workflow_get_next(), False

    def _workflow_simulate_on(self, record):
        """Describe what this step would do for ``record``, without doing it.

        :return: tuple ``(entries, next_step)`` where ``entries`` is a list of
            ``{'step_id', 'status', 'message'}``; ``status`` is one of ``ok``,
            ``error``, ``wait`` or ``stop``
        """
        self.ensure_one()

        def entry(status, message):
            return [{'step_id': self.id, 'status': status, 'message': message}]

        try:
            match self.step_type:
                case 'action':
                    action = self.sudo().action_id
                    if not action:
                        return entry('error', self.env._("No action configured.")), self._workflow_get_next()
                    if action.warning:
                        return entry('error', action.warning), self._workflow_get_next()
                    return entry('ok', self.env._("Would run this action.")), self._workflow_get_next()
                case 'delay':
                    return entry('wait', self.env._("Would wait here, then continue.")), self._workflow_get_next()
                case 'wait':
                    if self._workflow_check_condition(record):
                        next_step = self._workflow_get_branch_start('yes') or self._workflow_get_next()
                        return entry('ok', self.env._("Condition already met: would continue.")), next_step
                    return entry('wait', self.env._(
                        "Would wait here until the condition is met or the time runs out.",
                    )), self.browse()
                case 'loop':
                    return self._workflow_simulate_loop(record)
                case 'search':
                    return self._workflow_simulate_search(record)
                case 'try':
                    entries, stopped = self._workflow_simulate_branch('try', record)
                    return [
                        *entry('ok', self.env._("Would run the Try branch, and the other one only if it fails.")),
                        *entries,
                    ], self.browse() if stopped else self._workflow_get_next()
                case 'call':
                    called = self.sudo().called_automation_id
                    if not called:
                        return entry('error', self.env._("No workflow to call.")), self._workflow_get_next()
                    return entry('ok', self.env._(
                        "Would start \"%(workflow)s\".", workflow=called.name,
                    )), self._workflow_get_next()
                case 'stop':
                    return entry('stop', self.env._("The run would stop here.")), self.browse()
                case _:
                    message, next_step, __ = self._workflow_execute_on(None, record)
                    return entry('ok', message), next_step
        except DOMAIN_ERRORS as error:
            return entry('error', str(error)), self.browse()

    def _workflow_simulate_loop(self, record):
        self.ensure_one()
        if not self.loop_field_id:
            return [{
                'step_id': self.id, 'status': 'error', 'message': self.env._("No field configured."),
            }], self._workflow_get_next()
        items, __ = self._workflow_get_loop_records(record)
        entries = [{
            'step_id': self.id,
            'status': 'ok',
            'message': self.env._(
                "Would repeat for %(count)s records. Steps inside show the first one.", count=len(items),
            ),
        }]
        if items:
            body_entries, stopped = self._workflow_simulate_branch('body', items[0])
            entries.extend(body_entries)
            if stopped:
                return entries, self.browse()
        return entries, self._workflow_get_next()

    def _workflow_simulate_branch(self, branch, record):
        """Preview a nested branch: its entries, and whether a Stop ends the run."""
        entries = []
        step = self._workflow_get_branch_start(branch)
        while step:
            step_entries, step = step._workflow_simulate_on(record)
            entries.extend(step_entries)
            if step_entries[-1]['status'] == 'stop':
                return entries, True
        return entries, False

    def _workflow_simulate_search(self, record):
        self.ensure_one()

        def entry(status, message):
            return {'step_id': self.id, 'status': status, 'message': message}

        if not self.search_model_id:
            return [entry('error', self.env._("No records to find."))], self._workflow_get_next()
        items, __ = self._workflow_search_records(record)
        if not items:
            next_step = self._workflow_get_branch_start('no') or self._workflow_get_next()
            return [entry('ok', self.env._("No record found."))], next_step
        entries = [entry('ok', self.env._(
            "Would repeat for %(count)s records found. Steps inside show the first one.", count=len(items),
        ))]
        body_entries, stopped = self._workflow_simulate_branch('body', items[0])
        entries.extend(body_entries)
        return entries, self.browse() if stopped else self._workflow_get_next()

    def _workflow_get_card_data(self):
        """Values displayed by the builder on the card of this step."""
        self.ensure_one()
        step = self.sudo()
        data = {
            'id': self.id,
            'type': self.step_type,
            'title': self.display_name,
            'subtitle': '',
            'warning': '',
            'action_id': False,
        }
        match self.step_type:
            case 'action':
                if step.action_id:
                    states = dict(step.action_id._fields['state']._description_selection(self.env))
                    data['subtitle'] = states.get(step.action_id.state, '')
                    data['action_id'] = step.action_id.id
                    data['warning'] = step.action_id.warning or ''
                else:
                    data['warning'] = self.env._("No action configured.")
            case 'condition':
                data['subtitle'] = self.env._("Matching records go to Yes")
            case 'switch':
                data['subtitle'] = (
                    self.env._("1 case") if len(self.case_ids) == 1
                    else self.env._("%(count)s cases", count=len(self.case_ids))
                )
                if not self.case_ids:
                    data['warning'] = self.env._("Add at least one case.")
            case 'delay':
                data['subtitle'] = self.env._("Then continues automatically")
            case 'wait':
                data['subtitle'] = self.env._("At most %(duration)s", duration=self._workflow_get_duration_label())
            case 'loop':
                data['subtitle'] = self.env._("Up to %(count)s records", count=self.loop_limit)
                if not self.loop_field_id:
                    data['warning'] = self.env._("Choose the related records to go through.")
            case 'search':
                data['subtitle'] = self.env._("Up to %(count)s records", count=self.loop_limit)
                if not self.search_model_id:
                    data['warning'] = self.env._("Choose the records to find.")
            case 'try':
                data['subtitle'] = self.env._("Undoes the Try branch if it fails")
            case 'call':
                if not step.called_automation_id:
                    data['warning'] = self.env._("Choose the workflow to call.")
                else:
                    data['subtitle'] = self.env._("Starts it on the same record")
            case 'stop':
                data['subtitle'] = self.env._("Ends the run")
        return data
