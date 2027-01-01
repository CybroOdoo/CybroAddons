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
"""F16 and F2 for request types: free-form requests with their own fields."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import ApprovalCommon

DEFINITION = [
    {'name': 'destination', 'type': 'char', 'string': 'Destination'},
    {'name': 'notes', 'type': 'text', 'string': 'Notes'},
    {'name': 'amount', 'type': 'float', 'string': 'Amount'},
    {'name': 'leaving', 'type': 'date', 'string': 'Leaving'},
    {'name': 'class', 'type': 'selection', 'string': 'Class', 'selection': [['eco', 'Economy'], ['biz', 'Business']]},
    {'name': 'colleague', 'type': 'many2one', 'string': 'Colleague', 'comodel': 'res.users'},
]


class RequestCommon(ApprovalCommon):

    def setUp(self):
        super().setUp()
        self.flow = self.make_request_flow(request_properties_definition=DEFINITION)

    def draft(self, user=None, flow=None, **vals):
        return self.env['approval.management.request'].with_user(user or self.requester).create({
            'flow_id': (flow or self.flow).id, 'subject': 'Trip to Kochi', **vals})


@tagged('post_install', '-at_install')
class TestRequests(RequestCommon):

    def test_fields_of_the_type(self):
        request = self.draft(request_properties={
            'destination': 'Kochi', 'notes': 'n', 'amount': 250.5, 'leaving': '2027-01-05', 'class': 'biz',
            'colleague': self.outsider.id})
        self.assertEqual(request.state, 'draft')
        self.assertTrue(request.name.startswith('APR/'))
        request.invalidate_recordset()
        values = {item['name']: item.get('value') for item in request.read(['request_properties'])[0]
                  ['request_properties']}
        self.assertEqual(values['destination'], 'Kochi')
        self.assertEqual(values['amount'], 250.5)
        self.assertEqual(values['class'], 'biz')

    def test_form_shows_fields_when_type_chosen(self):
        with Form(self.env['approval.management.request'].with_user(self.requester)) as form:
            form.subject = 'From the form'
            form.flow_id = self.flow
            names = [item['name'] for item in form._values['request_properties']]
            self.assertIn('destination', names)
        self.assertEqual(form.record.state, 'draft')

    def test_numbers_are_consecutive(self):
        first, second = self.draft(), self.draft()
        self.assertEqual(int(second.name.rsplit('/', 1)[1]), int(first.name.rsplit('/', 1)[1]) + 1)

    def test_submit_approve(self):
        request = self.draft()
        self.assertFalse(self.todos(request))
        request.action_submit()
        self.assertEqual(request.state, 'pending')
        self.assertTrue(request.submit_date)
        self.assertEqual(self.todos(request).user_id, self.approver)
        with self.assertRaises(UserError):
            request.action_submit()
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'approved')
        self.assertFalse(request.run_state)
        self.assertIn('approved', self.history(request))

    def test_editable_only_in_draft(self):
        request = self.draft(description='first')
        request.write({'description': 'second', 'request_properties': {'destination': 'Pune'}})
        request.action_submit()
        for vals in ({'subject': 'x'}, {'description': 'x'}, {'request_properties': {'destination': 'x'}}):
            with self.assertRaises(UserError):
                request.write(vals)

    def test_reject_reset_submit_again(self):
        request = self.draft()
        request.action_submit()
        with self.assertRaises(UserError):
            request.action_reset_to_draft()
        self.decide(request, self.approver)
        request.action_reset_to_draft()
        self.assertEqual(request.state, 'draft')
        self.assertFalse(request.approver_ids)
        request.write({'subject': 'Cheaper trip'})
        request.action_submit()
        self.assertEqual(request.state, 'pending')
        self.assertIn('No budget', self.history(request), "the earlier round stays in the history")

    def test_withdraw_reset(self):
        request = self.draft()
        request.action_submit()
        request.action_withdraw()
        self.assertEqual(request.state, 'withdrawn')
        request.action_reset_to_draft()
        self.assertEqual(request.state, 'draft')

    def test_approved_cannot_be_reset(self):
        request = self.draft()
        request.action_submit()
        self.approve(request, self.approver)
        with self.assertRaises(UserError):
            request.action_reset_to_draft()

    def test_delete_only_draft(self):
        request = self.draft()
        request.action_submit()
        with self.assertRaises((UserError, AccessError)):
            request.unlink()
        with self.assertRaises(UserError):
            request.sudo().unlink()
        draft = self.draft()
        draft.unlink()
        self.assertFalse(draft.exists())

    def test_duplicate(self):
        request = self.draft(request_properties={'destination': 'Goa'})
        request.action_submit()
        copy = request.copy()
        self.assertEqual(copy.state, 'draft')
        self.assertNotEqual(copy.name, request.name)

    def test_attachments(self):
        request = self.draft()
        attachment = self.env['ir.attachment'].with_user(self.requester).create({
            'name': 'ticket.txt', 'raw': b'ticket', 'res_model': request._name, 'res_id': request.id})
        request.action_submit()
        self.assertEqual(attachment.with_user(self.approver).raw.content, b'ticket')
        with self.assertRaises(AccessError):
            attachment.with_user(self.outsider).read(['raw'])

    def test_type_no_longer_used(self):
        request = self.draft()
        self.flow.active = False
        with self.assertRaises(UserError):
            request.action_submit()

    def test_no_level_applies_is_approved_at_once(self):
        flow = self.make_request_flow(levels=[self.level(domain="[('subject', 'ilike', 'expensive')]")])
        request = self.draft(flow=flow)
        request.action_submit()
        self.assertEqual(request.state, 'approved')
        self.assertFalse(self.todos(request))

    def test_level_condition_on_type_field(self):
        flow = self.make_request_flow(request_properties_definition=DEFINITION, levels=[
            self.level(sequence=1),
            self.level(self.director, sequence=2, domain="[('request_properties.amount', '>', 100)]")])
        small = self.draft(flow=flow, request_properties={'amount': 50.0})
        small.action_submit()
        self.assertEqual(self.lines(small).mapped('state'), ['pending', 'skipped'])
        large = self.draft(flow=flow, request_properties={'amount': 500.0})
        large.action_submit()
        self.assertEqual(self.lines(large).mapped('state'), ['pending', 'waiting'])

    def test_own_request_refused_and_stays_draft(self):
        flow = self.make_request_flow(levels=[self.level(self.requester)])
        request = self.draft(flow=flow)
        with self.assertRaises(UserError):
            request.action_submit()
        self.assertEqual(request.state, 'draft')

    def test_only_requester_submits(self):
        request = self.draft()
        for user in (self.admin, self.outsider):
            with self.assertRaises(AccessError):
                request.with_user(user).action_submit()

    def test_request_type_only(self):
        button_flow = self.make_flow()
        with self.assertRaises((AccessError, UserError)):
            self.draft(flow=button_flow)
        request = self.draft()
        with self.assertRaises((AccessError, UserError)):
            request.write({'flow_id': button_flow.id})

    def test_group_members_change_after_submit(self):
        group = self.env['res.groups'].create({'name': 'amc g', 'user_ids': [Command.set(self.approver.ids)]})
        flow = self.make_request_flow(levels=[self.level(approver_type='group', group_id=group.id)])
        request = self.draft(flow=flow)
        request.action_submit()
        self.assertEqual(self.lines(request).user_id, self.approver)
