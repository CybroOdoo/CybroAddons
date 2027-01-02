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
from odoo import fields, models
from odoo.fields import Domain


class IrActionsServer(models.Model):
    """Add the "Start Workflow" action type and the workflow step usage.

    * ``state = 'workflow_studio'`` is the single, hidden action of a
      workflow rule: it starts a run for each triggering record.
    * ``usage = 'workflow_studio'`` marks the server actions owned by
      workflow action steps.
    """
    _inherit = 'ir.actions.server'

    state = fields.Selection(
        selection_add=[('workflow_studio', "Start Workflow")],
        ondelete={'workflow_studio': 'cascade'},
    )
    usage = fields.Selection(
        selection_add=[('workflow_studio', "Workflow Step")],
        ondelete={'workflow_studio': 'cascade'},
    )
    workflow_automation_id = fields.Many2one(
        comodel_name='base.automation',
        string="Workflow",
        index='btree_not_null',
        ondelete='cascade',
        help="Workflow whose action step owns this server action.",
    )

    def _compute_allowed_states(self):
        # "Start Workflow" is managed by the workflow itself, never offered.
        super()._compute_allowed_states()
        for action in self:
            action.allowed_states = [
                state for state in action.allowed_states if state != 'workflow_studio'
            ]

    def _get_eval_context(self, action=None):
        eval_context = super()._get_eval_context(action=action)
        if action and action.workflow_automation_id:
            # Error caught by the last Try / Catch step of the run, if any.
            eval_context['workflow_error'] = self.env.context.get('workflow_error', False)
        return eval_context

    def _get_children_domain(self):
        # A step action belongs to its step: other multi actions must not reuse it.
        return super()._get_children_domain() & Domain('workflow_automation_id', '=', False)

    def _run_action_workflow_studio_multi(self, eval_context=None):
        automation = self.base_automation_id
        records = eval_context.get('records') or eval_context.get('record')
        if automation.is_workflow and not automation.workflow_call_only and records:
            automation._workflow_start(records)
        return False
