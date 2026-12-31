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
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import WorkflowStudioCommon


@tagged('post_install', '-at_install')
class TestWorkflowSecurity(WorkflowStudioCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.workflow = cls._create_workflow()
        cls._add_step(cls.workflow, 'delay')
        cls._add_write_step(cls.workflow, 'Later', sequence=20)
        cls.partner = cls.env['res.partner'].create({'name': "Security test"})
        cls.waiting_run = cls.Run.search([('automation_id', '=', cls.workflow.id), ('res_id', '=', cls.partner.id)])
        cls.internal_user = new_test_user(cls.env, login='wfs_internal', groups='base.group_user')
        cls.workflow_user = new_test_user(
            cls.env, login='wfs_user', groups='workflow_automation_studio.group_workflow_studio_user',
        )
        cls.workflow_manager = new_test_user(
            cls.env, login='wfs_manager', groups='workflow_automation_studio.group_workflow_studio_manager',
        )

    def test_manager_is_an_administrator(self):
        self.assertTrue(self.workflow_manager.has_group('base.group_system'))
        self.assertFalse(self.workflow_user.has_group('base.group_system'))

    def test_internal_user_sees_no_runs(self):
        with self.assertRaises(AccessError):
            self.waiting_run.with_user(self.internal_user).read(['state'])

    def test_workflow_user_follows_runs(self):
        run = self.waiting_run.with_user(self.workflow_user)
        self.assertEqual(run.state, 'waiting')
        self.assertEqual(run.automation_id.name, self.workflow.name)
        self.assertTrue(run.next_step_id.display_name)
        run.action_cancel()
        self.assertEqual(self.waiting_run.state, 'cancelled')

    def test_workflow_user_cannot_edit_runs(self):
        # Pointing a run at another step or record, then retrying it, would
        # execute any workflow step as superuser.
        run = self.waiting_run.with_user(self.workflow_user)
        with self.assertRaises(AccessError):
            run.write({'state': 'failed', 'res_id': self.env.user.partner_id.id})

    def test_workflow_user_cannot_build(self):
        workflow = self.workflow.with_user(self.workflow_user)
        with self.assertRaises(AccessError):
            workflow.workflow_add_step('stop')
        with self.assertRaises(AccessError):
            self.Step.with_user(self.workflow_user).create({
                'automation_id': self.workflow.id, 'step_type': 'stop',
            })

    def test_workflow_user_sees_only_workflows(self):
        rule = self.Automation.create({
            'name': "Plain rule", 'model_id': self.partner_model.id, 'trigger': 'on_create',
        })
        with self.assertRaises(AccessError):
            rule.with_user(self.workflow_user).read(['name'])

    def test_manager_builds(self):
        workflow = self.workflow.with_user(self.workflow_manager)
        step_id = workflow.workflow_add_step('stop')
        self.assertTrue(self.Step.browse(step_id).exists())
        self.assertTrue(workflow.workflow_get_tree()['steps'])
