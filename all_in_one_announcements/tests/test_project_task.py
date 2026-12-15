# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProjectTask(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Project = cls.env['project.project']
        cls.Task = cls.env['project.task']
        cls.Stage = cls.env['project.task.type']

        cls.project = cls.Project.create({
            'name': 'Test Project',
        })

        cls.stage = cls.Stage.create({
            'name': 'In Progress',
            'project_ids': [Command.link(cls.project.id)],
        })

        cls.task = cls.Task.create({
            'name': 'Test Task',
            'project_id': cls.project.id,
            'stage_id': cls.stage.id,
        })

        cls.user = cls.env['res.users'].create({
            'name': 'Test Employee',
            'login': 'test_employee',
            'email': 'employee@example.com',
        })

    def test_is_announcement_send_field(self):
        """Check announcement field exists and defaults to False."""
        self.assertIn(
            'is_announcement_send',
            self.Task._fields
        )

        self.assertFalse(self.task.is_announcement_send)

    def test_task_assigned(self):
        """Check task_assigned processes In Progress tasks."""

        self.env['ir.config_parameter'].sudo().set_str(
            'all_in_one_announcements.is_email',
            False
        )

        result = self.Task.task_assigned()

        self.assertTrue(self.task.is_announcement_send)
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 4)

        task_results = result[0]

        project_result = next(
            (
                item for item in task_results
                if item['id'] == self.project.id
            ),
            None
        )

        self.assertIsNotNone(
            project_result,
            "Test project was not found in task_assigned results"
        )

        self.assertEqual(project_result['name'], self.project.name)
        self.assertEqual(project_result['model'], 'project.task')

    def test_task_assigned_does_not_process_other_stages(self):
        """Tasks outside In Progress should not be processed."""

        other_stage = self.Stage.create({
            'name': 'New',
            'project_ids': [Command.link(self.project.id)],
        })

        other_task = self.Task.create({
            'name': 'New Task',
            'project_id': self.project.id,
            'stage_id': other_stage.id,
        })

        self.Task.task_assigned()

        self.assertFalse(other_task.is_announcement_send)

    def test_task_assigned_prevents_duplicate_email(self):
        """Already processed tasks should not send another email."""

        self.task.is_announcement_send = True

        mail_count = self.env['mail.mail'].search_count([])

        self.Task.task_assigned()

        self.assertEqual(
            self.env['mail.mail'].search_count([]),
            mail_count
        )

    def test_task_assigned_sends_email(self):
        """Check email creation when email announcements are enabled."""

        self.env['ir.config_parameter'].sudo().set_str(
            'all_in_one_announcements.is_email',
            True
        )

        self.task.write({
            'user_ids': [Command.set(self.user.ids)],
            'is_announcement_send': False,
        })

        mail_count = self.env['mail.mail'].search_count([])

        self.Task.task_assigned()

        self.assertTrue(self.task.is_announcement_send)

        mails = self.env['mail.mail'].search([
            ('email_to', '=', self.user.email),
            ('subject', '=', 'Work Report'),
        ])

        self.assertEqual(len(mails), 1)
        self.assertEqual(
            self.env['mail.mail'].search_count([]),
            mail_count + 1
        )

    def test_get_pending_tasks(self):
        """Check pending task action for a specific project."""

        action = self.Task.get_pending_tasks(self.project.id)

        self.assertEqual(
            action['res_model'],
            'project.task'
        )

        self.assertEqual(
            action['type'],
            'ir.actions.act_window'
        )

        self.assertEqual(
            action['name'],
            self.project.name
        )

        self.assertEqual(
            action['domain'],
            [('id', 'in', self.task.ids)]
        )

        self.assertEqual(
            action['view_mode'],
            'kanban,list,form'
        )

        self.assertEqual(
            action['context'],
            {'no_breadcrumbs': True}
        )

        self.assertEqual(action['target'], 'main')

    def test_get_pending_tasks_with_no_tasks(self):
        """Test get_pending_tasks when no tasks are available."""

        project = self.env['project.project'].create({
            'name': 'Test Project',
        })

        result = self.env['project.task'].get_pending_tasks(
            project.id
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result['name'], project.name)
        self.assertEqual(result['type'], 'ir.actions.act_window')
        self.assertEqual(result['res_model'], 'project.task')
        self.assertEqual(result['domain'], [('id', 'in', [])])
        self.assertEqual(result['view_mode'], 'kanban,list,form')
        self.assertEqual(result['target'], 'main')