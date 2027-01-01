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
"""F2 and F13: order of levels, approver sources, skipped levels and own requests."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install')
class TestLevels(ApprovalCommon):

    def held(self, **vals):
        record = self.partner(**vals)
        self.click(self.requester, record)
        return record, self.requests_of(record)

    def test_second_level_asked_after_first(self):
        self.make_flow(levels=[
            self.level(self.director, name='Second', sequence=20),
            self.level(name='First', sequence=10)])
        record, request = self.held()
        self.assertEqual(self.lines(request).mapped('level_name'), ['First', 'Second'])
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        self.assertEqual(self.todos(request).user_id, self.approver)
        with self.assertRaises(AccessError):
            self.approve(request, self.director)
        self.approve(request, self.approver)
        self.assertEqual(self.lines(request).mapped('state'), ['approved', 'pending'])
        self.assertEqual(self.todos(request).user_id, self.director)
        self.assertFalse(record.comment)
        self.approve(request, self.director)
        self.assertEqual(request.state, 'approved')
        self.assertTrue(record.comment)

    def test_any_one(self):
        self.make_flow(levels=[self.level(self.approver + self.approver2, approval_type='any')])
        record, request = self.held()
        self.assertEqual(self.todos(request).user_id, self.approver + self.approver2)
        self.approve(request, self.approver2)
        self.assertEqual(request.state, 'approved')
        self.assertFalse(self.todos(request))
        self.assertEqual(self.lines(request).mapped('state'), ['closed', 'approved'])
        with self.assertRaises((UserError, AccessError)):
            self.approve(request, self.approver)

    def test_everyone(self):
        self.make_flow(levels=[self.level(self.approver + self.approver2, approval_type='all')])
        record, request = self.held()
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'pending')
        self.assertFalse(record.comment)
        self.assertEqual(self.todos(request).user_id, self.approver2)
        with self.assertRaises(AccessError):
            self.approve(request, self.approver)
        self.approve(request, self.approver2)
        self.assertEqual(request.state, 'approved')
        self.assertTrue(record.comment)

    def test_group_level(self):
        group = self.env['res.groups'].create({
            'name': 'amc finance', 'user_ids': [Command.set((self.approver + self.approver2).ids)]})
        self.make_flow(levels=[self.level(approver_type='group', group_id=group.id)])
        record, request = self.held()
        self.assertEqual(self.lines(request).user_id, self.approver + self.approver2)
        self.approve(request, self.approver2)
        self.assertEqual(request.state, 'approved')

    def test_user_field_level(self):
        field = self.env['ir.model.fields']._get('res.partner', 'user_id')
        self.make_flow(levels=[
            self.level(approver_type='field', user_field_id=field.id, name='Salesperson', sequence=1),
            self.level(self.director, name='Director', sequence=2)])
        record, request = self.held(user_id=self.approver2.id)
        self.assertEqual(self.lines(request)[0].user_id, self.approver2)
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        # decision of fix round 1 (R16): a needed level with an empty user field refuses the click
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'Fill in'):
            self.click(self.requester, record)
        self.assertFalse(self.requests_of(record))
        self.assertFalse(record.comment)

    def test_empty_field_of_a_level_that_is_not_needed(self):
        field = self.env['ir.model.fields']._get('res.partner', 'user_id')
        self.make_flow(levels=[
            self.level(approver_type='field', user_field_id=field.id, sequence=1, domain="[('color', '>', 5)]"),
            self.level(self.director, sequence=2)])
        record, request = self.held(color=1)
        self.assertEqual(self.lines(request).mapped('state'), ['skipped', 'pending'])

    def test_level_condition(self):
        self.make_flow(levels=[
            self.level(name='Manager', sequence=1),
            self.level(self.director, name='Director', sequence=2, domain="[('color', '>', 5)]")])
        record, request = self.held(color=2)
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'skipped'])
        panel = self.env['approval.management.request'].with_user(self.requester).get_document_status(
            'res.partner', record.id)
        self.assertEqual([level['state'] for level in panel[0]['levels']], ['pending', 'skipped'])
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'approved')
        record, request = self.held(color=8)
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'pending')
        self.approve(request, self.director)
        self.assertEqual(request.state, 'approved')

    def test_no_level_applies_runs_normally(self):
        self.make_flow(levels=[self.level(domain="[('color', '>', 5)]")])
        record, request = self.held(color=1)
        self.assertFalse(request)
        self.assertTrue(record.comment)

    def test_portal_user_in_group_is_never_asked(self):
        group = self.env['res.groups'].create({
            'name': 'amc mixed', 'user_ids': [Command.set((self.approver + self.portal).ids)]})
        self.make_flow(levels=[self.level(approver_type='group', group_id=group.id, approval_type='all')])
        record, request = self.held()
        self.assertEqual(self.lines(request).user_id, self.approver)


@tagged('post_install', '-at_install')
class TestOwnRequests(ApprovalCommon):

    def test_requester_left_out(self):
        self.make_flow(levels=[self.level(self.requester + self.approver, approval_type='all')])
        record = self.partner()
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.assertEqual(self.lines(request).user_id, self.approver)
        with self.assertRaises(AccessError):
            self.approve(request, self.requester)

    def test_nobody_left_refuses_click(self):
        self.make_flow(levels=[self.level(self.requester)])
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'Nobody can approve'):
            self.click(self.requester, record)
        self.assertFalse(self.requests_of(record))
        self.assertFalse(record.comment)

    def test_nobody_left_at_later_level_refuses_click(self):
        self.make_flow(levels=[self.level(sequence=1), self.level(self.requester, sequence=2)])
        record = self.partner()
        with self.assertRaises(UserError):
            self.click(self.requester, record)
        self.assertFalse(self.requests_of(record))

    def test_allowed_own_request(self):
        self.make_flow(levels=[self.level(self.requester)], allow_own=True)
        record = self.partner()
        self.click(self.requester, record)
        self.assertFalse(record.comment)
        self.approve(self.requests_of(record), self.requester)
        self.assertTrue(record.comment)

    def test_archived_approver_not_asked(self):
        self.make_flow(levels=[self.level(self.approver + self.approver2, approval_type='all')])
        self.approver2.action_archive()
        record = self.partner()
        self.click(self.requester, record)
        self.assertEqual(self.lines(self.requests_of(record)).user_id, self.approver)

    def test_only_approver_archived_refuses_click(self):
        self.make_flow()
        self.approver.action_archive()
        record = self.partner()
        with self.assertRaises(UserError):
            self.click(self.requester, record)
        self.assertFalse(self.requests_of(record))

    def test_approver_archived_while_waiting(self):
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.approver.action_archive()
        self.decide(request, self.admin, 'approved', 'left the company', for_others=True)
        self.assertEqual(request.state, 'approved')
        self.assertTrue(record.comment)
