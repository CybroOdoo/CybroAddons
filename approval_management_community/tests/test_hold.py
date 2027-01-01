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
"""F4, F5 and F8: holding the click, list selections, internal calls and to-dos."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ARCHIVE, ApprovalCommon


@tagged('post_install', '-at_install')
class TestHoldClick(ApprovalCommon):

    def test_click_is_held_and_says_who(self):
        self.make_flow()
        record = self.partner()
        answer = self.click(self.requester, record)
        self.assertEqual(answer['tag'], 'display_notification')
        self.assertIn('Amc_Approver', answer['params']['message'])
        self.assertFalse(record.comment)
        request = self.requests_of(record)
        self.assertRecordValues(request, [{
            'state': 'pending', 'requester_id': self.requester.id, 'document_name': 'Document',
            'button_label': 'Stamp'}])
        self.assertTrue(request.name.startswith('APR/'))
        self.assertEqual(self.todos(request).user_id, self.approver)

    def test_method_button_is_held(self):
        self.make_flow(key=ARCHIVE)
        record = self.partner()
        self.call(self.requester, record)
        self.assertTrue(record.active)
        self.approve(self.requests_of(record), self.approver)
        self.assertFalse(record.active)

    def test_second_click_makes_no_second_request(self):
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record)
        self.click(self.requester, record)
        self.click(self.outsider, record)
        self.assertEqual(len(self.requests_of(record)), 1)
        self.assertEqual(len(self.todos(self.requests_of(record))), 1)
        self.assertFalse(record.comment)

    def test_same_id_twice_makes_one_request(self):
        self.make_flow(key=ARCHIVE)
        record = self.partner()
        model = self.env['res.partner'].with_user(self.requester)
        from odoo.service import model as service_model
        service_model.call_kw(model, 'action_archive', [[record.id, record.id]], {})
        self.assertEqual(len(self.requests_of(record)), 1)

    def test_list_selection(self):
        self.make_flow(domain="[('color', '>', 5)]")
        passing = self.partner('small 1', color=1) + self.partner('small 2', color=2)
        waiting = self.partner('big 1', color=7) + self.partner('big 2', color=8)
        answer = self.click(self.requester, passing + waiting)
        self.assertTrue(all(passing.mapped('comment')))
        self.assertFalse(any(waiting.mapped('comment')))
        self.assertEqual(len(self.requests_of(waiting)), 2)
        self.assertFalse(self.requests_of(passing))
        self.assertIn('Waiting for approval: 2', answer['params']['message'])
        self.assertIn('Went through: 2', answer['params']['message'])

    def test_action_menu_entry_running_same_method_is_held(self):
        self.make_flow(key=ARCHIVE)
        action = self._server_action('Archive All', "records.action_archive()")
        record = self.partner()
        self.run_action(self.requester, action, record)
        self.assertTrue(record.active)
        self.approve(self.requests_of(record), self.approver)
        self.assertFalse(record.active)

    def test_action_that_contains_the_held_action(self):
        self.make_flow()
        parent = self.env['ir.actions.server'].create({
            'name': 'Both', 'model_id': self.partner_model.id, 'state': 'multi',
            'binding_model_id': self.partner_model.id, 'child_ids': [Command.set(self.stamp.ids)]})
        record = self.partner()
        self.run_action(self.requester, parent, record)
        self.assertFalse(record.comment)
        self.assertEqual(self.requests_of(record).state, 'pending')

    def test_other_actions_and_methods_pass(self):
        self.make_flow(key=ARCHIVE)
        action = self._server_action('Note', "records.write({'comment': 'n'})")
        record = self.partner()
        self.run_action(self.requester, action, record)
        self.assertTrue(record.comment)
        self.call(self.requester, record, 'write', args=[{'active': False}])
        self.assertFalse(record.active)
        self.assertFalse(self.requests_of(record))

    def test_internal_calls_are_not_held(self):
        self.make_flow(key=ARCHIVE)
        self.make_flow()
        first, second, third, fourth = [self.partner(str(number)) for number in range(4)]
        # a method called by other server code, also with the rights of the person
        first.with_user(self.requester).action_archive()
        self.assertFalse(first.active)
        # a server action run by other server code
        self.stamp.with_user(self.requester).with_context(
            active_model='res.partner', active_ids=second.ids, active_id=second.id).sudo().run()
        self.assertTrue(second.comment)
        # a scheduled action: the scheduler runs its server action in the superuser's name or as its user
        cron = self.env['ir.cron'].create({
            'name': 'amc cron', 'model_id': self.partner_model.id, 'state': 'code',
            'user_id': self.requester.id,
            'code': 'env["res.partner"].browse(%d).action_archive()' % third.id})
        cron.ir_actions_server_id.with_user(self.requester).sudo().run()
        self.assertFalse(third.active)
        # superuser calls (module data, other modules in sudo)
        from odoo.service import model as service_model
        service_model.call_kw(self.env['res.partner'].sudo(), 'action_archive', [fourth.ids], {})
        self.assertFalse(fourth.active)
        self.assertFalse(self.env['approval.management.request'].search([('res_model', '=', 'res.partner'),
                         ('res_id', 'in', (first + second + third + fourth).ids)]))

    def test_portal_user_not_held(self):
        self.make_flow(key=ARCHIVE)
        record = self.partner()
        with self.assertRaises(AccessError):
            self.call(self.portal, record)
        self.assertFalse(self.requests_of(record))
        self.assertTrue(record.active)

    def test_document_without_access_is_not_held_nor_named(self):
        self.make_flow(model='res.partner')
        company = self.env['res.company'].create({'name': 'amc hidden company'})
        record = self.partner('Secret Name', company_id=company.id)
        with self.assertRaises(AccessError):
            self.click(self.requester, record)
        self.assertFalse(self.requests_of(record))

    def test_ids_sent_as_text(self):
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record, context={'active_ids': [str(record.id)], 'active_id': str(record.id)})
        self.assertEqual(self.requests_of(record).state, 'pending')
        self.assertFalse(record.comment)
        with self.assertRaises(UserError):
            self.click(self.requester, record, context={'active_ids': ['abc'], 'active_id': False})

    def test_client_context_cannot_preset_the_request(self):
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record, context={
            'default_state': 'approved', 'default_run_state': 'done', 'default_requester_id': self.director.id})
        request = self.requests_of(record)
        self.assertRecordValues(request, [{
            'state': 'pending', 'run_state': False, 'requester_id': self.requester.id}])

    def test_todos_removed_when_decided_or_ended(self):
        self.make_flow(levels=[self.level(self.approver + self.approver2, approval_type='all')])
        record = self.partner()
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.approve(request, self.approver)
        self.assertEqual(self.todos(request).user_id, self.approver2)
        request.with_user(self.requester).action_withdraw()
        self.assertFalse(self.todos(request))

    def test_requester_is_told(self):
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.approve(request, self.approver)
        told = request.message_ids.filtered(lambda message: self.requester.partner_id in message.partner_ids)
        self.assertTrue(told)
        self.assertIn('Approved', str(told[0].body))
