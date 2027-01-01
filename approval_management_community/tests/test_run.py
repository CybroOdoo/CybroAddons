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
"""F9 to F12 and F17: the automatic run, failures, questions, rejection, key fields and history."""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ApprovalCommon

LOG = 'odoo.addons.approval_management_community.models.approval_management_request'


class RunCommon(ApprovalCommon):

    def held(self, code=None, levels=None, record=None, **flow_vals):
        """Hold a click on the action that has this code."""
        action = self._server_action('Act', code) if code else self.stamp
        flow = self.make_flow(key='action:%d' % action.id, levels=levels, **flow_vals)
        record = record or self.partner()
        self.run_action(self.requester, action, record)
        return record, self.requests_of(record)[-1:], action, flow


@tagged('post_install', '-at_install')
class TestRun(RunCommon):

    def test_runs_once_with_requester_rights(self):
        record, request, _action, _flow = self.held(
            "records.write({'color': record.color + 1, 'comment': str(env.uid) + ' ' + str(env.su)})")
        self.approve(request, self.approver)
        self.assertEqual(record.color, 1)
        self.assertIn('%d False' % self.requester.id, str(record.comment))
        self.assertEqual(request.run_state, 'done')
        with self.assertRaises((UserError, AccessError)):
            self.approve(request, self.approver)
        self.assertEqual(record.color, 1)

    def test_failure_keeps_approvals_and_run_again(self):
        record, request, action, _flow = self.held(
            "records.write({'color': 3})\nif not record.ref:\n    raise UserError('Set a reference first.')")
        self.approve(request, self.approver)
        self.assertRecordValues(request, [{'state': 'approved', 'run_state': 'failed'}])
        self.assertIn('Set a reference first.', request.run_message)
        self.assertEqual(record.color, 0, "the failed action must be undone")
        self.assertEqual(self.lines(request).mapped('state'), ['approved'])
        with self.assertRaises(AccessError):
            request.with_user(self.approver).action_run_again()
        record.ref = 'R1'
        request.with_user(self.requester).action_run_again()
        self.assertEqual(request.run_state, 'done')
        self.assertEqual(record.color, 3)
        with self.assertRaises(AccessError):
            request.with_user(self.requester).action_run_again()

    def test_administrator_run_again_uses_requester_rights(self):
        record, request, _action, _flow = self.held(
            "if not record.ref:\n    raise UserError('x')\nrecords.write({'comment': str(env.uid)})")
        self.approve(request, self.approver)
        record.ref = 'R1'
        request.with_user(self.admin).action_run_again()
        self.assertIn(str(self.requester.id), str(record.comment))

    def test_click_again_after_failure_runs_again(self):
        record, request, action, _flow = self.held("if not record.ref:\n    raise UserError('x')")
        self.approve(request, self.approver)
        record.ref = 'R1'
        self.run_action(self.requester, action, record)
        self.assertEqual(request.run_state, 'done')
        self.assertEqual(len(self.requests_of(record)), 1)

    def test_requester_lost_access(self):
        record, request, _action, _flow = self.held()
        self.requester.group_ids = [Command.unlink(self.env.ref('base.group_partner_manager').id)]
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'approved')
        self.assertEqual(request.run_state, 'failed')
        self.assertFalse(record.comment)
        self.assertTrue(request.run_message)

    def test_requester_archived(self):
        record, request, _action, _flow = self.held()
        self.requester.action_archive()
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'failed')
        self.assertFalse(record.comment)

    @mute_logger('odoo.sql_db')
    def test_database_error_is_stored(self):
        record, request, _action, _flow = self.held(
            "env['res.partner.category'].create({'name': False})")
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'failed')
        self.assertTrue(request.run_message)

    @mute_logger(LOG)
    def test_code_error_is_stored(self):
        record, request, _action, _flow = self.held("1 / 0")
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'failed')
        self.assertIn('division', request.run_message)

    def test_action_removed_before_run(self):
        record, request, action, _flow = self.held("pass")
        action.unlink()
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'failed')

    def test_document_deleted(self):
        record, request, _action, _flow = self.held()
        record.unlink()
        answer = self.approve(request, self.approver)
        self.assertEqual(request.state, 'withdrawn')
        self.assertFalse(self.todos(request))
        self.assertIn('no longer exists', answer['params']['message'])


ALWAYS_ASKS = """records.write({'color': 4})
action = {'type': 'ir.actions.act_window', 'res_model': 'res.country', 'view_mode': 'form', 'target': 'new'}
"""


@tagged('post_install', '-at_install')
class TestQuestion(RunCommon):

    def approved_question(self):
        record, request, action, flow = self.held(ALWAYS_ASKS)
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'question')
        self.assertEqual(record.color, 0, "the action that asked must be undone")
        return record, request, action

    def test_requester_passes_and_answers(self):
        record, request, action = self.approved_question()
        answer = self.run_action(self.requester, action, record)
        self.assertEqual(answer['type'], 'ir.actions.act_window')
        self.assertEqual(record.color, 4)
        self.assertTrue(request.pass_date)
        self.assertEqual(len(self.requests_of(record)), 1)

    def test_pass_for_requester_only(self):
        record, request, action = self.approved_question()
        self.run_action(self.outsider, action, record)
        self.assertEqual(record.color, 0)
        self.assertFalse(request.pass_date)

    def test_pass_for_that_document_only(self):
        record, request, action = self.approved_question()
        other = self.partner('Other')
        self.run_action(self.requester, action, other)
        self.assertEqual(other.color, 0)
        self.assertEqual(self.requests_of(other).state, 'pending')

    def test_pass_for_that_button_only(self):
        record, request, action = self.approved_question()
        self.make_flow()
        self.click(self.requester, record)
        self.assertFalse(record.comment)

    def test_pass_ends_after_24_hours(self):
        record, request, action = self.approved_question()
        self.run_action(self.requester, action, record)
        first = fields.Datetime.now() - timedelta(hours=23)
        request.sudo().pass_date = first
        record.color = 0
        self.run_action(self.requester, action, record)
        self.assertEqual(record.color, 4, "still within 24 hours")
        self.assertEqual(request.sudo().pass_date, first, "a later click must not extend the pass")
        request.sudo().pass_date = fields.Datetime.now() - timedelta(hours=25)
        record.color = 0
        self.run_action(self.requester, action, record)
        self.assertEqual(record.color, 0)
        self.assertEqual(request.run_state, 'done')
        self.assertEqual(self.requests_of(record).mapped('state'), ['approved', 'pending'])


@tagged('post_install', '-at_install')
class TestRejectWithdraw(RunCommon):

    def test_reject_needs_reason_and_ends(self):
        record, request, _action, _flow = self.held(
            levels=[self.level(sequence=1), self.level(self.director, sequence=2)])
        with self.assertRaises(UserError):
            self.decide(request, self.approver, reason='  ')
        self.assertEqual(request.state, 'pending')
        self.decide(request, self.approver, reason='Too expensive')
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(self.lines(request).mapped('state'), ['rejected', 'closed'])
        self.assertFalse(self.todos(request))
        self.assertFalse(record.comment)
        self.assertIn('Too expensive', self.history(request))
        self.click(self.requester, record)
        self.assertEqual(self.requests_of(record).mapped('state'), ['rejected', 'pending'])

    def test_withdraw_and_click_again(self):
        record, request, _action, _flow = self.held()
        with self.assertRaises(AccessError):
            request.with_user(self.approver).action_withdraw()
        request.with_user(self.requester).action_withdraw()
        self.assertEqual(request.state, 'withdrawn')
        with self.assertRaises(UserError):
            self.approve(request, self.approver)
        self.click(self.requester, record)
        self.assertEqual(self.requests_of(record).mapped('state'), ['withdrawn', 'pending'])

    def test_administrator_may_withdraw(self):
        _record, request, _action, _flow = self.held()
        request.with_user(self.admin).action_withdraw()
        self.assertEqual(request.state, 'withdrawn')


@tagged('post_install', '-at_install')
class TestKeyFields(RunCommon):

    def test_prefilled_from_condition_and_editable(self):
        flow = self.make_flow(domain="[('color', '>', 1)]",
                              levels=[self.level(domain="[('ref', '!=', False)]")])
        self.assertEqual(set(flow.key_field_ids.mapped('name')), {'color', 'ref'})
        name = self.env['ir.model.fields']._get('res.partner', 'name')
        flow.with_user(self.admin).key_field_ids = [Command.link(name.id)]
        self.assertIn('name', flow.key_field_ids.mapped('name'))
        flow.with_user(self.admin).domain = "[('color', '>', 2)]"
        self.assertIn('name', flow.key_field_ids.mapped('name'), "a chosen field must stay")

    def held_two_levels(self):
        record, request, action, flow = self.held(
            record=self.partner(color=7), domain="[('color', '>', 5)]",
            levels=[self.level(sequence=1), self.level(self.director, sequence=2)])
        self.approve(request, self.approver)
        return record, request, action

    def test_change_restarts_at_decision(self):
        record, request, _action = self.held_two_levels()
        record.color = 9
        answer = self.approve(request, self.director)
        self.assertIn('7', answer['params']['message'])
        self.assertIn('9', answer['params']['message'])
        self.assertEqual(request.state, 'pending')
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        self.assertEqual(self.todos(request).user_id, self.approver, "the approver is told")
        self.assertIn('starts again', self.history(request))
        self.assertEqual(request.key_values[0]['text'], '9')
        self.approve(request, self.approver)
        self.approve(request, self.director)
        self.assertTrue(record.comment)

    def test_change_restarts_at_click(self):
        record, request, action = self.held_two_levels()
        record.color = 9
        self.run_action(self.requester, action, record)
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        self.assertEqual(len(self.requests_of(record)), 1)

    def test_change_below_condition_lets_the_click_through(self):
        record, request, action = self.held_two_levels()
        record.color = 1
        self.run_action(self.requester, action, record)
        self.assertTrue(record.comment)
        self.assertEqual(request.state, 'withdrawn')

    def test_change_hands_the_document_to_another_rule(self):
        record, request, action = self.held_two_levels()
        other = self.make_flow(key='action:%d' % action.id, domain="[('color', '<=', 5)]", sequence=20,
                               levels=[self.level(self.approver2)])
        record.color = 1
        self.run_action(self.requester, action, record)
        self.assertFalse(record.comment)
        self.assertEqual(request.state, 'withdrawn')
        self.assertEqual(self.requests_of(record)[-1].flow_id, other)

    def test_decision_after_change_does_not_run_under_a_weaker_rule(self):
        """Small documents need one approver, large ones the director. It grows while the approver decides."""
        record, request, action, flow = self.held(record=self.partner(color=1), domain="[('color', '<=', 5)]")
        self.make_flow(key='action:%d' % action.id, domain="[('color', '>', 5)]",
                       levels=[self.level(self.director)])
        record.color = 9
        self.approve(request, self.approver)
        current = self.requests_of(record)[-1]
        self.assertFalse(record.comment, 'a large document ran without the director')
        self.assertEqual(current.state, 'pending')
        self.assertEqual(self.lines(current).filtered(lambda line: line.state == 'pending').user_id, self.director)
        self.approve(current, self.director)
        self.assertTrue(record.comment)

    def test_restart_keeps_the_rule_when_none_matches_any_more(self):
        record, request, _action, flow = self.held(record=self.partner(color=1), domain="[('color', '<=', 5)]")
        record.color = 9
        self.approve(request, self.approver)
        self.assertEqual((request.state, request.flow_id), ('pending', flow))
        self.assertFalse(record.comment)

    def test_change_checked_before_run_again(self):
        record, request, _action, _flow = self.held(
            "if not record.ref:\n    raise UserError('x')\nrecords.write({'comment': 'ran'})",
            record=self.partner(color=7), domain="[('color', '>', 5)]")
        self.approve(request, self.approver)
        record.write({'ref': 'r', 'color': 8})
        request.with_user(self.requester).action_run_again()
        self.assertFalse(record.comment)
        self.assertEqual(request.state, 'pending')

    def test_unrelated_change_does_not_restart(self):
        record, request, _action = self.held_two_levels()
        record.name = 'Renamed'
        self.approve(request, self.director)
        self.assertEqual(request.state, 'approved')


@tagged('post_install', '-at_install')
class TestHistory(RunCommon):

    def test_every_step_with_name_and_time(self):
        record, request, _action, _flow = self.held(
            "if not record.ref:\n    raise UserError('no reference')")
        self.approve(request, self.approver)
        record.ref = 'r'
        request.with_user(self.requester).action_run_again()
        messages = request.message_ids.sorted('id')
        history = self.history(request)
        for text in ('Approval requested', 'Level “Level” approved', 'no reference', 'was run'):
            self.assertIn(text, history)
        submitted = messages.filtered(lambda m: 'Approval requested' in str(m.body))
        decided = messages.filtered(lambda m: 'Level “Level” approved' in str(m.body))
        self.assertEqual(submitted.author_id, self.requester.partner_id)
        self.assertEqual(decided.author_id, self.approver.partner_id)
        self.assertTrue(all(messages.mapped('date')))
        self.assertEqual(self.lines(request).decided_by_id, self.approver)
        self.assertTrue(self.lines(request).date)
