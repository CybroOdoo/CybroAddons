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
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.base.models.ir_cron import IrCron
from odoo.addons.workflow_automation_studio.models.base_automation import SYNC_START_LIMIT

from .common import WorkflowStudioCommon


@tagged('post_install', '-at_install')
class TestWorkflowEngine(WorkflowStudioCommon):

    def _create_partner(self, **values):
        return self.env['res.partner'].create({'name': "Engine test", **values})

    def _make_due(self, run):
        run.resume_at = fields.Datetime.now() - timedelta(minutes=1)

    def test_actions_run_in_order(self):
        workflow = self._create_workflow()
        self._add_write_step(workflow, 'First', field='function', sequence=10)
        self._add_write_step(workflow, 'Second', field='ref', sequence=20)

        partner = self._create_partner()
        run = self._runs(workflow, partner)
        self.assertEqual(run.state, 'done')
        self.assertEqual((partner.function, partner.ref), ('First', 'Second'))
        self.assertEqual(run.log_ids.mapped('status'), ['done', 'done'])

    def test_filters_of_the_rule_apply(self):
        workflow = self._create_workflow(filter_domain="[('phone', '!=', False)]")
        self._add_write_step(workflow, 'With phone')
        person = self._create_partner()
        self.assertFalse(self._runs(workflow, person))

    def test_condition_branches_then_continue(self):
        workflow = self._create_workflow()
        condition = self._add_step(
            workflow, 'condition', name="Phone?", condition_domain="[('phone', '!=', False)]",
        )
        self._add_write_step(workflow, 'Phone', parent=condition, branch='yes')
        self._add_write_step(workflow, 'No phone', parent=condition, branch='no')
        self._add_write_step(workflow, 'After', field='ref', sequence=20)

        with_phone = self._create_partner(phone='+32 470 00 00 00')
        without_phone = self._create_partner()
        self.assertEqual((with_phone.function, with_phone.ref), ('Phone', 'After'))
        self.assertEqual((without_phone.function, without_phone.ref), ('No phone', 'After'))

    def test_switch(self):
        workflow = self._create_workflow()
        switch = self._add_step(workflow, 'switch', name="Kind", case_ids=[
            (0, 0, {'name': "Has phone", 'sequence': 1, 'domain': "[('phone', '!=', False)]"}),
            (0, 0, {'name': "Has email", 'sequence': 2, 'domain': "[('email', '!=', False)]"}),
        ])
        phone_case, email_case = switch.case_ids
        self._add_write_step(workflow, 'Phone', parent=switch, branch='case', case=phone_case)
        self._add_write_step(workflow, 'Email', parent=switch, branch='case', case=email_case)
        self._add_write_step(workflow, 'Other', parent=switch, branch='otherwise')

        self.assertEqual(self._create_partner(phone='+1 555 0100', email='a@example.com').function, 'Phone')
        self.assertEqual(self._create_partner(email='b@example.com').function, 'Email')
        self.assertEqual(self._create_partner().function, 'Other')

    def test_delay_pauses_then_resumes(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'delay', delay_amount=2, delay_unit='days')
        self._add_write_step(workflow, 'Later', sequence=20)

        partner = self._create_partner()
        run = self._runs(workflow, partner)
        self.assertEqual(run.state, 'waiting')
        self.assertFalse(partner.function)
        self.assertGreater(run.resume_at, fields.Datetime.now() + timedelta(days=1))

        self._make_due(run)
        with patch.object(IrCron, '_commit_progress', return_value=60.0):
            self.Run._cron_resume_waiting_runs()
        self.assertEqual(run.state, 'done')
        self.assertEqual(partner.function, 'Later')

    def test_many_records_start_in_the_background(self):
        workflow = self._create_workflow()
        self._add_write_step(workflow, 'Done')
        partners = self.env['res.partner'].create([{'name': f"Imported {i}"} for i in range(60)])
        runs = self._runs(workflow, partners)
        self.assertEqual(len(runs), 60)
        # The first runs of the transaction ran at once, the others wait for the cron.
        self.assertEqual(len(runs.filtered(lambda r: r.state == 'done')), SYNC_START_LIMIT)
        self.assertEqual(len(runs.filtered(lambda r: r.state == 'waiting')), 60 - SYNC_START_LIMIT)

        with patch.object(IrCron, '_commit_progress', return_value=60.0):
            self.Run._cron_resume_waiting_runs()
        self.assertEqual(set(runs.mapped('state')), {'done'})
        self.assertEqual(set(partners.mapped('function')), {'Done'})

    def test_cron_skips_archived_workflows(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'delay')
        run = self._runs(workflow, self._create_partner())
        self._make_due(run)
        workflow.active = False
        with patch.object(IrCron, '_commit_progress', return_value=60.0):
            self.Run._cron_resume_waiting_runs()
        self.assertEqual(run.state, 'waiting')

    def test_wait_until_condition_met(self):
        workflow = self._create_workflow()
        wait = self._add_step(
            workflow, 'wait', name="Email?", condition_domain="[('email', '!=', False)]",
            delay_amount=3, delay_unit='days',
        )
        self._add_write_step(workflow, 'Met', parent=wait, branch='yes')
        self._add_write_step(workflow, 'Timed out', parent=wait, branch='no')

        partner = self._create_partner()
        run = self._runs(workflow, partner)
        self.assertEqual(run.state, 'waiting')
        deadline = run.wait_deadline
        self.assertTrue(deadline)

        # Still not met: keeps waiting with the same deadline.
        self._make_due(run)
        run._workflow_resume()
        self.assertEqual((run.state, run.wait_deadline), ('waiting', deadline))

        partner.email = 'later@example.com'
        self._make_due(run)
        run._workflow_resume()
        self.assertEqual(run.state, 'done')
        self.assertEqual(partner.function, 'Met')

    def test_wait_until_times_out(self):
        workflow = self._create_workflow()
        wait = self._add_step(workflow, 'wait', name="Email?", condition_domain="[('email', '!=', False)]")
        self._add_write_step(workflow, 'Met', parent=wait, branch='yes')
        self._add_write_step(workflow, 'Timed out', parent=wait, branch='no')

        partner = self._create_partner()
        run = self._runs(workflow, partner)
        run.wait_deadline = fields.Datetime.now() - timedelta(minutes=1)
        self._make_due(run)
        run._workflow_resume()
        self.assertEqual(run.state, 'done')
        self.assertEqual(partner.function, 'Timed out')

    def test_resume_now_ends_a_wait(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'delay')
        wait = self._add_step(
            workflow, 'wait', sequence=20, name="Email?", condition_domain="[('email', '!=', False)]",
        )
        self._add_write_step(workflow, 'Met', parent=wait, branch='yes')
        self._add_write_step(workflow, 'Timed out', parent=wait, branch='no')
        partner = self._create_partner()
        run = self._runs(workflow, partner)

        # Resuming the delay starts the wait with its full time limit.
        run.action_resume_now()
        self.assertEqual(run.state, 'waiting')
        self.assertGreater(run.wait_deadline, fields.Datetime.now())

        # Resuming the wait ends it: the condition is not met, so it times out.
        run.action_resume_now()
        self.assertEqual(run.state, 'done')
        self.assertEqual(partner.function, 'Timed out')

    def test_loop_over_related_records(self):
        workflow = self._create_workflow(filter_domain="[('child_ids', '!=', False)]")
        loop = self._add_step(
            workflow, 'loop', loop_field_id=self.env.ref('base.field_res_partner__child_ids').id,
            loop_domain="[('email', '!=', False)]",
        )
        self._add_write_step(workflow, 'Looped', parent=loop, branch='body')

        company = self._create_partner(child_ids=[
            (0, 0, {'name': "With email", 'email': 'c1@example.com'}),
            (0, 0, {'name': "Without email"}),
        ])
        with_email, without_email = company.child_ids.sorted('name')
        self.assertEqual(with_email.function, 'Looped')
        self.assertFalse(without_email.function)

    def test_call_workflow(self):
        called = self._create_workflow(name="Called", workflow_call_only=True)
        self._add_write_step(called, 'From called', field='ref')
        caller = self._create_workflow(name="Caller")
        self._add_step(caller, 'call', called_automation_id=called.id)

        partner = self._create_partner()
        caller_run = self._runs(caller, partner)
        called_run = self._runs(called, partner)
        self.assertEqual(len(called_run), 1, "Call-only workflows don't react to their trigger")
        self.assertEqual(called_run.parent_run_id, caller_run)
        self.assertEqual(partner.ref, 'From called')

    def test_circular_call_fails_the_run(self):
        first = self._create_workflow(name="First")
        second = self._create_workflow(name="Second", workflow_call_only=True)
        self._add_step(first, 'call', called_automation_id=second.id)
        self._add_step(second, 'call', called_automation_id=first.id)
        first.workflow_allow_reentry = True

        with mute_logger('odoo.addons.workflow_automation_studio.models.workflow_studio_run'):
            partner = self._create_partner()
        second_run = self._runs(second, partner)
        self.assertEqual(second_run.state, 'failed')
        self.assertIn("Circular call", second_run.error_message)

    def test_stop_step(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'stop')
        self._add_write_step(workflow, 'Never', sequence=20)
        partner = self._create_partner()
        self.assertEqual(self._runs(workflow, partner).state, 'done')
        self.assertFalse(partner.function)

    def _create_failing_workflow(self, policy):
        workflow = self._create_workflow(workflow_error_policy=policy)
        self._add_write_step(workflow, 'Before failure', sequence=10)
        failing = self.env['ir.actions.server'].create({
            'name': "Fail",
            'model_id': self.partner_model.id,
            'usage': 'workflow_studio',
            'workflow_automation_id': workflow.id,
            'state': 'code',
            'code': "raise UserError('Step failed on purpose')",
        })
        self._add_step(workflow, 'action', sequence=20, action_id=failing.id)
        return workflow, failing

    def test_error_policy_log_and_retry(self):
        workflow, failing = self._create_failing_workflow('log')
        with mute_logger('odoo.addons.workflow_automation_studio.models.workflow_studio_run'):
            partner = self._create_partner()
        run = self._runs(workflow, partner)
        self.assertTrue(partner.exists(), "The triggering change is kept")
        self.assertEqual(run.state, 'failed')
        self.assertIn('Step failed on purpose', run.error_message)
        self.assertFalse(partner.function, "The failed segment was rolled back")
        self.assertEqual(run.log_ids[-1].status, 'failed')

        failing.code = "record.write({'ref': 'Fixed'})"
        run.action_retry()
        self.assertEqual(run.state, 'done')
        self.assertEqual((partner.function, partner.ref), ('Before failure', 'Fixed'))

    def test_error_policy_block(self):
        self._create_failing_workflow('block')
        with mute_logger('odoo.addons.base_automation.models.base_automation'), \
                self.assertRaisesRegex(UserError, 'Step failed on purpose'):
            self._create_partner()

    def test_reentry(self):
        workflow = self._create_workflow(trigger='on_create_or_write')
        self._add_step(workflow, 'delay')
        partner = self._create_partner()
        partner.function = 'Changed'
        self.assertEqual(len(self._runs(workflow, partner)), 1)

        workflow.workflow_allow_reentry = True
        partner.function = 'Changed again'
        self.assertEqual(len(self._runs(workflow, partner)), 2)

    def test_run_on_record_refuses_busy_records(self):
        workflow = self._create_workflow(workflow_call_only=True)
        self._add_step(workflow, 'delay')
        partner = self._create_partner()
        run_id = workflow.workflow_run_on_record(partner.id)
        self.assertEqual(self.Run.browse(run_id).state, 'waiting')
        with self.assertRaises(UserError):
            workflow.workflow_run_on_record(partner.id)

    def test_deleted_record_cancels_the_run(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'delay')
        partner = self._create_partner()
        run = self._runs(workflow, partner)
        partner.unlink()
        run._workflow_resume()
        self.assertEqual(run.state, 'cancelled')

    def test_cancel_and_resume_now(self):
        workflow = self._create_workflow()
        self._add_step(workflow, 'delay', delay_amount=5)
        self._add_write_step(workflow, 'Resumed', sequence=20)
        first = self._create_partner()
        second = self._create_partner()

        self._runs(workflow, first).action_resume_now()
        self.assertEqual(first.function, 'Resumed')
        second_run = self._runs(workflow, second)
        second_run.action_cancel()
        self.assertEqual(second_run.state, 'cancelled')
        with self.assertRaises(UserError):
            second_run.action_retry()

    def test_preview_changes_nothing(self):
        workflow = self._create_workflow(workflow_call_only=True)
        condition = self._add_step(
            workflow, 'condition', name="Phone?", condition_domain="[('phone', '!=', False)]",
        )
        yes_step = self._add_write_step(workflow, 'Phone', parent=condition, branch='yes')
        no_step = self._add_write_step(workflow, 'No phone', parent=condition, branch='no')
        delay = self._add_step(workflow, 'delay', sequence=20)

        person = self._create_partner()
        result = workflow.workflow_simulate(person.id)
        visited = [entry['step_id'] for entry in result['path']]
        self.assertEqual(visited, [condition.id, no_step.id, delay.id])
        self.assertNotIn(yes_step.id, visited)
        self.assertFalse(person.function)
        self.assertFalse(self._runs(workflow, person))

    def test_cleanup_of_old_runs(self):
        workflow = self._create_workflow()
        self._add_write_step(workflow, 'Done')
        old_run = self._runs(workflow, self._create_partner())
        old_run.date_end = fields.Datetime.now() - timedelta(days=200)
        recent_run = self._runs(workflow, self._create_partner())
        self.Run._gc_finished_runs()
        self.assertFalse(old_run.exists())
        self.assertTrue(recent_run.exists())
