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
import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes

from .common import WorkflowStudioCommon


@tagged('post_install', '-at_install')
class TestWorkflowTransfer(HttpCase, WorkflowStudioCommon):

    def _build(self):
        called = self._create_workflow(name="Called one", workflow_call_only=True)
        self._add_write_step(called, 'Called')
        workflow = self._create_workflow(
            name="Everything", filter_domain="[('email', '!=', False)]", workflow_error_policy='block',
            workflow_allow_reentry=True,
        )
        switch = self._add_step(workflow, 'switch', name="Kind", sequence=10, case_ids=[
            (0, 0, {'name': "Phone", 'domain': "[('phone', '!=', False)]"}),
        ])
        self._add_write_step(workflow, 'Case', parent=switch, branch='case', case=switch.case_ids)
        self._add_step(workflow, 'delay', delay_amount=3, delay_unit='weeks', parent=switch, branch='otherwise')
        search = self._add_step(
            workflow, 'search', sequence=20, search_model_id=self.partner_model.id,
            search_domain="[('email', '=', record.email)]", loop_limit=7,
            search_link_field_id=self.env['ir.model.fields']._get('res.partner', 'parent_id').id,
        )
        container = self._add_step(workflow, 'try', name="Safe", parent=search, branch='body')
        self._add_write_step(workflow, 'Tried', parent=container, branch='try')
        self._add_step(workflow, 'stop', parent=container, branch='catch')
        loop = self._add_step(
            workflow, 'loop', sequence=30,
            loop_field_id=self.env['ir.model.fields']._get('res.partner', 'child_ids').id,
        )
        activity = self.env['ir.actions.server'].create({
            'name': "Plan", 'model_id': self.partner_model.id, 'usage': 'workflow_studio',
            'workflow_automation_id': workflow.id, 'state': 'next_activity',
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'activity_summary': "Call", 'activity_user_type': 'specific', 'activity_user_id': self.env.user.id,
        })
        self._add_step(workflow, 'action', action_id=activity.id, parent=loop, branch='body')
        self._add_step(workflow, 'call', called_automation_id=called.id, sequence=40)
        return workflow, called

    def test_round_trip(self):
        workflow, called = self._build()
        workflows = workflow | called
        exported = json.loads(json.dumps(workflows._workflow_export_data()))
        imported, notes = self.Automation._workflow_import_data(exported)
        self.assertFalse(notes)
        self.assertEqual(imported.mapped('active'), [False, False])
        self.assertEqual(imported._workflow_export_data(), exported)
        call = imported[0].workflow_step_ids.filtered(lambda s: s.step_type == 'call')
        self.assertEqual(call.called_automation_id, imported[1], "Calls must stay inside the imported file")
        self.assertFalse(imported.workflow_step_ids & workflows.workflow_step_ids)
        self.assertEqual(imported.mapped('action_server_ids.state'), ['workflow_studio'] * 2)

    def test_imported_workflow_runs(self):
        called = self._build()[1]
        imported, __ = self.Automation._workflow_import_data(called._workflow_export_data())
        imported.active = True
        partner = self.env['res.partner'].create({'name': "P"})
        imported.workflow_run_on_record(partner.id)
        self.assertEqual(partner.function, 'Called')

    def test_templates_round_trip(self):
        templates = self.Automation.with_context(active_test=False).search([('workflow_is_template', '=', True)])
        self.assertEqual(len(templates), 5)
        imported, notes = self.Automation._workflow_import_data(templates._workflow_export_data())
        self.assertFalse(notes)
        self.assertFalse(any(imported.mapped('workflow_is_template')))

    def test_missing_records_are_reported(self):
        workflow, __ = self._build()
        data = workflow._workflow_export_data()
        workflow.name = "Renamed"
        text = json.dumps(data).replace('mail.mail_activity_data_todo', 'x.y').replace('To-Do', 'Unknown type')
        data = json.loads(text.replace('Called one', 'Missing one'))
        wizard = self.env['workflow.studio.import'].create({'file': BinaryBytes(json.dumps(data).encode())})
        action = wizard.action_import()
        self.assertEqual(action['res_model'], 'workflow.studio.import')
        self.assertIn('Missing one', wizard.notes)
        self.assertIn('Unknown type', wizard.notes)
        wizard.invalidate_recordset()
        self.assertEqual(wizard.automation_ids.mapped('active'), [False])
        self.assertEqual(wizard.action_open_workflows()['res_id'], wizard.automation_ids.id)

    def test_missing_link_field_finds_nothing(self):
        workflow, __ = self._build()
        data = json.loads(json.dumps(workflow._workflow_export_data()).replace('"name": "parent_id"', '"name": "gone_id"'))
        imported, notes = self.Automation._workflow_import_data(data)
        self.assertTrue(any('gone_id' in note for note in notes))
        search = imported.workflow_step_ids.filtered(lambda s: s.step_type == 'search')
        self.assertFalse(search._workflow_search_records(self.env.user.partner_id)[0])

    def test_invalid_files(self):
        for content in (b'nope', b'\xff\xfe', b'[]', b'{"format": "workflow_automation_studio", "version": 1, "workflows": [{}]}',
                        b'{"format": "workflow_automation_studio", "version": 1, "workflows": [{"model": "no.model"}]}',
                        b'{"format": "workflow_automation_studio", "version": 2, "workflows": []}'):
            with self.subTest(content=content), self.assertRaises(UserError):
                self.env['workflow.studio.import'].create({'file': BinaryBytes(content)}).action_import()

    def test_export_download_and_access(self):
        workflow, __ = self._build()
        url = workflow.action_workflow_export()['url']
        new_test_user(self.env, 'wf_viewer', groups='workflow_automation_studio.group_workflow_studio_user')
        self.authenticate('wf_viewer', 'wf_viewer')
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate('admin', 'admin')
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Everything.json', response.headers['Content-Disposition'])
        self.assertEqual(response.json()['workflows'][0]['name'], "Everything")
        self.assertEqual(self.url_open('/workflow_automation_studio/export?ids=x').status_code, 400)
        viewer = self.env['res.users'].search([('login', '=', 'wf_viewer')])
        with self.assertRaises(AccessError):
            self.env['workflow.studio.import'].with_user(viewer).create({})
