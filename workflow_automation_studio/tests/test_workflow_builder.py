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
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import WorkflowStudioCommon


@tagged('post_install', '-at_install')
class TestWorkflowBuilder(WorkflowStudioCommon):

    def test_start_action_follows_the_workflow(self):
        workflow = self._create_workflow()
        start_actions = workflow.action_server_ids
        self.assertEqual(start_actions.mapped('state'), ['workflow_studio'])
        self.assertEqual(start_actions.model_id, self.partner_model)

        user_model = self.env.ref('base.model_res_users')
        # Changing the model resets the trigger in base_automation: set both.
        workflow.write({'model_id': user_model.id, 'trigger': 'on_create'})
        self.assertEqual(workflow.action_server_ids.mapped('state'), ['workflow_studio'])
        self.assertEqual(workflow.action_server_ids.model_id, user_model)

    def test_model_locked_once_steps_exist(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'stop')
        with self.assertRaises(UserError):
            workflow.model_id = self.env.ref('base.model_res_users')

    def test_unsupported_trigger(self):
        with self.assertRaises(ValidationError):
            self._create_workflow(trigger='on_unlink')

    def test_start_workflow_type_is_never_offered(self):
        action = self._create_action(self._create_workflow(), "Some action")
        self.assertNotIn('workflow_studio', action.allowed_states)

    def test_add_and_move_steps(self):
        workflow = self._create_workflow()
        stop_id = workflow.workflow_add_step('stop')
        condition = self._add_step(workflow, 'condition', name="Phone?", condition_domain="[('phone', '!=', False)]")
        condition.workflow_move_to(0)
        stop = self.Step.browse(stop_id)
        self.assertEqual(workflow._workflow_get_first_step(), condition)

        action = self._create_action(workflow, "Set job")
        yes_id = workflow.workflow_add_step('action', parent_id=condition.id, branch='yes', index=0, action_id=action.id)
        self.assertEqual(condition._workflow_get_branch_start('yes').id, yes_id)

        stop.workflow_move(-1)
        self.assertEqual(workflow._workflow_get_first_step(), stop)

    def test_tree_layout(self):
        workflow = self._create_workflow()
        switch = self._add_step(workflow, 'switch', name="Kind", case_ids=[
            (0, 0, {'name': "Has phone", 'domain': "[('phone', '!=', False)]"}),
        ])
        case = switch.case_ids
        self._add_write_step(workflow, 'Company', parent=switch, branch='case', case=case)
        loop = self._add_step(
            workflow, 'loop', sequence=20, loop_field_id=self.env.ref('base.field_res_partner__child_ids').id,
        )

        tree = workflow.workflow_get_tree()
        self.assertEqual([s['type'] for s in tree['steps']], ['switch', 'loop'])
        switch_data = tree['steps'][0]
        self.assertEqual([b['branch'] for b in switch_data['branches']], ['case', 'otherwise'])
        self.assertEqual(switch_data['branches'][0]['case_id'], case.id)
        self.assertEqual(len(switch_data['branches'][0]['steps']), 1)
        loop_branch = tree['steps'][1]['branches'][0]
        self.assertEqual(loop_branch['branch'], 'body')
        field_label = self.env.ref('base.field_res_partner__child_ids').field_description
        self.assertEqual(loop_branch['label'], f"For each: {field_label}")
        self.assertEqual(loop_branch['model_id'], self.partner_model.id)
        self.assertEqual(loop.model_id, self.partner_model)

    def test_card_labels(self):
        workflow = self._create_workflow()
        delay = self._add_step(workflow, 'delay', delay_amount=1, delay_unit='days')
        wait = self._add_step(workflow, 'wait', sequence=20, name="Phone?", delay_amount=3, delay_unit='weeks')
        switch = self._add_step(workflow, 'switch', sequence=30, name="Kind", case_ids=[
            (0, 0, {'name': "Has phone", 'domain': "[('phone', '!=', False)]"}),
        ])
        self.assertEqual(delay.display_name, "Wait 1 day")
        self.assertEqual(wait._workflow_get_card_data()['subtitle'], "At most 3 weeks")
        self.assertEqual(switch._workflow_get_card_data()['subtitle'], "1 case")

    def test_structure_constraints(self):
        workflow = self._create_workflow()
        condition = self._add_step(workflow, 'condition', name="Company?")
        with self.assertRaises(ValidationError, msg="An If / Else has no 'body' branch"):
            self._add_step(workflow, 'stop', parent=condition, branch='body')

        loop = self._add_step(
            workflow, 'loop', sequence=20, loop_field_id=self.env.ref('base.field_res_partner__child_ids').id,
        )
        with self.assertRaises(ValidationError, msg="No delay inside a loop"):
            self._add_step(workflow, 'delay', parent=loop, branch='body')

        user_action = self._create_action(
            workflow, "Wrong model", field='login', value='x', model=self.env.ref('base.model_res_users'),
        )
        with self.assertRaises(ValidationError, msg="Action model must match the step model"):
            self._add_step(workflow, 'action', action_id=user_action.id)

        with self.assertRaises(ValidationError, msg="A workflow cannot call itself"):
            self._add_step(workflow, 'call', called_automation_id=workflow.id)

        with self.assertRaises(ValidationError, msg="Invalid filter"):
            self._add_step(workflow, 'condition', name="Bad", condition_domain="[('no_such_field', '=', 1)]")

    def test_delete_step_removes_branch_and_cancels_runs(self):
        workflow = self._create_workflow()
        condition = self._add_step(workflow, 'condition', name="Company?")
        inner = self._add_write_step(workflow, 'Yes', parent=condition, branch='yes')
        inner_action = inner.action_id
        partner = self.env['res.partner'].create({'name': "Waiting partner"})
        run = self.Run.create({
            'automation_id': workflow.id, 'res_model': 'res.partner', 'res_id': partner.id,
            'state': 'waiting', 'next_step_id': inner.id,
        })

        condition.unlink()
        self.assertFalse(inner.exists())
        self.assertFalse(inner_action.exists())
        self.assertEqual(run.state, 'cancelled')

    def test_copy_and_templates(self):
        template = self.env.ref('workflow_automation_studio.workflow_template_missing_email')
        self.assertFalse(template.active)
        action = template.action_workflow_use_template()
        workflow = self.Automation.browse(action['res_id'])

        self.assertTrue(workflow.active)
        self.assertFalse(workflow.workflow_is_template)
        self.assertEqual(len(workflow.workflow_step_ids), len(template.workflow_step_ids))
        self.assertFalse(workflow.workflow_step_ids.action_id & template.workflow_step_ids.action_id)
        self.assertEqual(workflow.workflow_step_ids.action_id.workflow_automation_id, workflow)
        self.assertEqual(
            sorted(workflow.workflow_step_ids.mapped('display_name')),
            sorted(template.workflow_step_ids.mapped('display_name')),
            "Copied steps and actions keep their names",
        )
        self.assertEqual(workflow.action_server_ids.mapped('name'), ["Start workflow"])
        wait = workflow._workflow_get_first_step()
        self.assertEqual(wait.step_type, 'wait')
        self.assertEqual(set(wait.child_ids.mapped('branch')), {'yes', 'no'})

        with self.assertRaises(UserError):
            workflow.action_workflow_use_template()

    def test_templates_load_cleanly(self):
        templates = self.Automation.with_context(active_test=False).search([('workflow_is_template', '=', True)])
        self.assertEqual(len(templates), 5)
        for template in templates:
            for card in template.workflow_get_tree()['steps']:
                self.assertFalse(card['warning'], f"{template.name}: {card['title']}")
