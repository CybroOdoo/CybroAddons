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
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import WorkflowStudioCommon


@tagged('post_install', '-at_install')
class TestWorkflowSearchTry(WorkflowStudioCommon):

    def _add_code_step(self, workflow, code, **values):
        action = self.env['ir.actions.server'].create({
            'name': "Code", 'model_id': self.partner_model.id, 'usage': 'workflow_studio',
            'workflow_automation_id': workflow.id, 'state': 'code', 'code': code,
        })
        return self._add_step(workflow, 'action', action_id=action.id, **values)

    def _add_search(self, workflow, **values):
        return self._add_step(workflow, 'search', search_model_id=self.partner_model.id, **values)

    # ---- Find records ----

    def test_search_with_record_values(self):
        others = self.env['res.partner'].create([
            {'name': "Same", 'email': 'dup@example.com'},
            {'name': "Other", 'email': 'else@example.com'},
        ])
        workflow = self._create_workflow()
        search = self._add_search(
            workflow, search_domain="[('email', '=', record.email), ('id', '!=', record.id)]",
        )
        self._add_write_step(workflow, 'Duplicate', parent=search, branch='body')
        self._add_write_step(workflow, 'Unique', parent=search, branch='no')
        self._add_write_step(workflow, 'After', field='ref', sequence=20)

        partner = self.env['res.partner'].create({'name': "New", 'email': 'dup@example.com'})
        self.assertEqual(others.mapped('function'), ['Duplicate', False])
        self.assertEqual((partner.function, partner.ref), (False, 'After'))
        self.assertEqual(self._runs(workflow, partner).state, 'done')

        unique = self.env['res.partner'].create({'name': "New", 'email': 'unique@example.com'})
        self.assertEqual((unique.function, unique.ref), ('Unique', 'After'))

    def test_search_same_value(self):
        Partner = self.env['res.partner']
        others = Partner.create([{'name': "A", 'ref': 'ab_1'}, {'name': "B", 'ref': 'abx1'}, {'name': "C"}])
        workflow = self._create_workflow(workflow_call_only=True)
        search = self._add_search(
            workflow, search_match_field_id=self.env['ir.model.fields']._get('res.partner', 'ref').id,
        )
        find = search._workflow_search_records
        self.assertEqual(find(Partner.create({'name': "N", 'ref': 'AB_1'}))[0], others[0])
        self.assertFalse(find(Partner.create({'name': "N"}))[0], "No value must not match other empty values")
        with self.assertRaises(ValidationError):
            self._add_step(
                workflow, 'search', search_model_id=self.env.ref('base.model_res_country').id,
                search_match_field_id=self.env['ir.model.fields']._get('res.country', 'code').id,
            )

    def test_search_linked_records_and_limit(self):
        company = self.env['res.partner'].create({'name': "Company"})
        contacts = self.env['res.partner'].create([{'name': f"C{i}", 'parent_id': company.id} for i in range(3)])
        workflow = self._create_workflow(workflow_call_only=True)
        search = self._add_search(
            workflow, loop_limit=2,
            search_link_field_id=self.env['ir.model.fields']._get('res.partner', 'parent_id').id,
        )
        self._add_write_step(workflow, 'Found', parent=search, branch='body')
        run = self.Run.browse(workflow.workflow_run_on_record(company.id))
        self.assertEqual(run.state, 'done')
        self.assertEqual(len(contacts.filtered(lambda c: c.function == 'Found')), 2)
        self.assertIn("2", run.log_ids.message)

    def test_search_other_model(self):
        country_model = self.env.ref('base.model_res_country')
        workflow = self._create_workflow(workflow_call_only=True)
        search = self._add_step(
            workflow, 'search', search_model_id=country_model.id, search_domain="[('code', '=', 'BE')]",
        )
        step = self._add_write_step(workflow, 'Found', field='name', parent=search, branch='body', model=country_model)
        self.assertEqual(step.model_id, country_model)
        partner = self.env['res.partner'].create({'name': "P"})
        workflow.workflow_run_on_record(partner.id)
        self.assertEqual(self.env.ref('base.be').name, 'Found')
        with self.assertRaises(ValidationError):
            search.search_model_id = self.partner_model

    def test_search_checks(self):
        workflow = self._create_workflow()
        with self.assertRaises(ValidationError):
            self._add_search(workflow, search_domain="[('no_such_field', '=', 1)]")
        with self.assertRaises(ValidationError):
            self._add_search(
                workflow, search_link_field_id=self.env['ir.model.fields']._get('res.partner', 'country_id').id,
            )
        search = self._add_search(workflow)
        with self.assertRaises(ValidationError):
            self._add_step(workflow, 'delay', parent=search, branch='body')
        self._add_step(workflow, 'delay', parent=search, branch='no')

    def test_search_preview(self):
        workflow = self._create_workflow(workflow_call_only=True)
        search = self._add_search(workflow, search_domain="[('id', '=', record.id)]", search_skip_self=False)
        inner = self._add_write_step(workflow, 'Never', parent=search, branch='body')
        partner = self.env['res.partner'].create({'name': "P"})
        path = workflow.workflow_simulate(partner.id)['path']
        self.assertEqual([entry['step_id'] for entry in path], [search.id, inner.id])
        self.assertFalse(partner.function)

    # ---- Try / Catch ----

    def _create_try_workflow(self, code, **values):
        workflow = self._create_workflow(workflow_call_only=True, **values)
        container = self._add_step(workflow, 'try', name="Risky")
        self._add_write_step(workflow, 'Changed', parent=container, branch='try', sequence=10)
        self._add_code_step(workflow, code, parent=container, branch='try', sequence=20)
        self._add_code_step(
            workflow, "record.write({'ref': 'Caught: %s' % workflow_error})", parent=container, branch='catch',
        )
        self._add_write_step(workflow, 'https://after.example.com', field='website', sequence=20)
        return workflow, container

    def test_try_failure_is_undone_and_caught(self):
        for policy in ('log', 'block'):
            with self.subTest(policy=policy):
                workflow, __ = self._create_try_workflow("raise UserError('boom')", workflow_error_policy=policy)
                partner = self.env['res.partner'].create({'name': "P"})
                run = self.Run.browse(workflow.workflow_run_on_record(partner.id))
                self.assertEqual(run.state, 'done')
                self.assertFalse(partner.function, "The Try branch must be undone")
                self.assertEqual((partner.ref, partner.website), ('Caught: boom', 'https://after.example.com'))
                self.assertEqual(run.caught_error, 'boom')

    @mute_logger('odoo.sql_db')
    def test_try_survives_sql_error(self):
        workflow, __ = self._create_try_workflow("env.cr.execute('SELECT no_such_column FROM res_partner')")
        partner = self.env['res.partner'].create({'name': "P"})
        run = self.Run.browse(workflow.workflow_run_on_record(partner.id))
        self.assertEqual(run.state, 'done')
        self.assertTrue(partner.ref.startswith('Caught: '))

    def test_try_success_skips_catch(self):
        workflow, __ = self._create_try_workflow("pass")
        partner = self.env['res.partner'].create({'name': "P"})
        run = self.Run.browse(workflow.workflow_run_on_record(partner.id))
        self.assertEqual((partner.function, partner.ref), ('Changed', False))
        self.assertEqual(partner.website, 'https://after.example.com')
        self.assertFalse(run.caught_error)

    def test_error_in_catch_fails_the_run(self):
        workflow, container = self._create_try_workflow("raise UserError('boom')")
        self._add_code_step(workflow, "raise UserError('again')", parent=container, branch='catch', sequence=5)
        partner = self.env['res.partner'].create({'name': "P"})
        run = self.Run.browse(workflow.workflow_run_on_record(partner.id))
        self.assertEqual((run.state, run.error_message), ('failed', 'again'))

    def test_stop_and_pause_in_try(self):
        workflow = self._create_workflow(workflow_call_only=True)
        container = self._add_step(workflow, 'try')
        self._add_step(workflow, 'stop', parent=container, branch='try')
        with self.assertRaises(ValidationError):
            self._add_step(workflow, 'wait', name="W", parent=container, branch='try')
        self._add_step(workflow, 'delay', parent=container, branch='catch')
        self._add_write_step(workflow, 'After', sequence=20)
        partner = self.env['res.partner'].create({'name': "P"})
        run = self.Run.browse(workflow.workflow_run_on_record(partner.id))
        self.assertEqual(run.state, 'done')
        self.assertFalse(partner.function)

    def test_duplicates_template(self):
        template = self.env.ref('workflow_automation_studio.workflow_template_duplicates')
        self.env['base.automation'].browse(template.action_workflow_use_template()['res_id'])
        first = self.env['res.partner'].create({'name': "First", 'email': 'twice@example.com'})
        before = len(first.message_ids)
        self.env['res.partner'].create({'name': "Second", 'email': 'Twice@example.com'})
        self.assertEqual(len(first.message_ids), before + 1)
