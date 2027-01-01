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
"""Access rights per role, protected fields over RPC, imports."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.service import model as service_model
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .common import ApprovalCommon

REFUSED = (AccessError, UserError, ValueError)


class AccessCommon(ApprovalCommon):

    def setUp(self):
        super().setUp()
        self.flow = self.make_flow()
        self.type = self.make_request_flow()
        self.record = self.partner()
        self.click(self.requester, self.record)
        self.request = self.requests_of(self.record)
        self.draft = self.env['approval.management.request'].with_user(self.requester).create(
            {'flow_id': self.type.id, 'subject': 'Draft'})

    def rpc(self, user, model, method, *args, context=None):
        with self.env.cr.savepoint():
            return service_model.call_kw(
                self.env[model].with_user(user), method, list(args), {'context': context or {}})

    def assertUntouched(self):
        self.env.invalidate_all()
        self.assertRecordValues(self.request.sudo(), [{
            'state': 'pending', 'run_state': False, 'requester_id': self.requester.id}])
        self.assertEqual(self.draft.sudo().state, 'draft')
        self.assertEqual(self.lines(self.request).mapped('state'), ['pending'])
        self.assertEqual(self.lines(self.request).user_id, self.approver)


@tagged('post_install', '-at_install')
class TestProtectedFields(AccessCommon):

    PROTECTED = {
        'state': 'approved', 'run_state': 'done', 'requester_id': 1, 'res_model': 'res.partner', 'res_id': 1,
        'button_key': 'method:unlink', 'held_call': {'method': 'unlink'}, 'key_values': [], 'company_id': 1,
        'name': 'APR/X', 'pass_date': '2027-01-01 00:00:00', 'approver_ids': [(5, 0, 0)], 'revision': 0,
        'submit_date': False, 'document_name': 'x', 'button_label': 'x', 'run_message': 'x', 'kind': 'request',
    }

    def test_write_refused_for_every_role(self):
        for user in (self.requester, self.approver, self.admin, self.outsider):
            for record in (self.draft, self.request):
                for name, value in self.PROTECTED.items():
                    with self.assertRaises(REFUSED, msg='%s %s %s' % (user.login, record.sudo().state, name)):
                        self.rpc(user, record._name, 'write', record.ids, {name: value})
        self.assertUntouched()

    def test_web_save_refused(self):
        with self.assertRaises(REFUSED):
            self.rpc(self.requester, 'approval.management.request', 'web_save', self.draft.ids,
                     {'state': 'approved'}, {})
        self.assertUntouched()

    def test_create_with_protected_values_refused(self):
        for name, value in self.PROTECTED.items():
            with self.assertRaises(REFUSED, msg=name):
                self.rpc(self.requester, 'approval.management.request', 'create',
                         [{'flow_id': self.type.id, 'subject': 's', name: value}])

    def test_default_context_ignored(self):
        new_id = self.rpc(self.requester, 'approval.management.request', 'create',
                          [{'flow_id': self.type.id, 'subject': 's'}], context={
                              'default_state': 'approved', 'default_requester_id': self.director.id,
                              'default_run_state': 'done'})
        new = self.env['approval.management.request'].sudo().browse(new_id)
        self.assertRecordValues(new, [{'state': 'draft', 'run_state': False, 'requester_id': self.requester.id}])

    def test_approver_lines_refused(self):
        line = self.request.sudo().approver_ids
        for user in (self.requester, self.approver, self.admin, self.outsider):
            for method, args in (
                ('write', [line.ids, {'state': 'approved'}]),
                ('write', [line.ids, {'user_id': user.id}]),
                ('unlink', [line.ids]),
                ('create', [[{'request_id': self.request.id, 'level': 1, 'level_name': 'x',
                              'approval_type': 'any', 'user_id': user.id}]]),
            ):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, method)):
                    self.rpc(user, 'approval.management.approver', method, *args)
        self.assertUntouched()

    def test_pending_request_cannot_be_deleted(self):
        for user in (self.requester, self.approver, self.admin, self.outsider):
            with self.assertRaises(REFUSED):
                self.rpc(user, 'approval.management.request', 'unlink', self.request.ids)
        self.assertTrue(self.request.exists())

    def test_private_methods_not_callable(self):
        for method in ('_decide', '_close', '_ask_next_level', '_run_held_action', '_call_or_hold'):
            model = 'approval.management.flow' if method == '_call_or_hold' else 'approval.management.request'
            with self.assertRaises((AccessError, AttributeError)):
                self.rpc(self.requester, model, method, self.request.ids)

    def test_held_call_not_readable(self):
        for user in (self.requester, self.approver, self.admin):
            with self.assertRaises(AccessError):
                self.request.with_user(user).read(['held_call'])

    def test_import(self):
        if 'base_import.import' not in self.env:
            self.skipTest('base_import is not installed')
        model = 'approval.management.request'

        def run(user, header, row, dryrun):
            wizard = self.env['base_import.import'].with_user(user).create({
                'res_model': model, 'file': BinaryBytes(('%s\n%s\n' % (header, row)).encode()),
                'file_type': 'text/csv', 'file_name': 'i.csv'})
            columns = header.split(',')
            return wizard.execute_import(columns, columns, {
                'quoting': '"', 'separator': ',', 'has_headers': True, 'encoding': 'utf-8',
                'date_format': '%Y-%m-%d', 'datetime_format': '%Y-%m-%d %H:%M:%S'}, dryrun=dryrun)

        Request = self.env[model].sudo()
        count = Request.search_count([])
        result = run(self.requester, 'subject,flow_id', 'Imported,Travel', True)
        self.assertFalse(result.get('messages'), result)
        self.assertEqual(Request.search_count([]), count)
        result = run(self.requester, 'subject,flow_id', 'Imported,Travel', False)
        self.assertFalse(result.get('messages'), result)
        imported = Request.search([('subject', '=', 'Imported')])
        self.assertRecordValues(imported, [{'state': 'draft', 'requester_id': self.requester.id}])
        for dryrun in (True, False):
            result = run(self.requester, 'subject,flow_id,state', 'Forged,Travel,Approved', dryrun)
            self.assertTrue(result.get('messages'), 'state must not be importable (dryrun=%s)' % dryrun)
        self.assertFalse(Request.search([('subject', '=', 'Forged')]))


@tagged('post_install', '-at_install')
class TestRoles(AccessCommon):

    def test_flows(self):
        Flow = self.env['approval.management.flow']
        for user in (self.requester, self.outsider):
            self.assertIn(self.type, Flow.with_user(user).search([]).sudo())
            self.assertNotIn(self.flow, Flow.with_user(user).search([]).sudo())
            with self.assertRaises(AccessError):
                self.flow.with_user(user).read(['name'])
            for record in (self.flow, self.type):
                with self.assertRaises(AccessError):
                    record.with_user(user).write({'allow_own': True})
                with self.assertRaises(AccessError):
                    record.with_user(user).unlink()
                with self.assertRaises(AccessError):
                    record.level_ids.with_user(user).write({'user_ids': [Command.set(user.ids)]})
            with self.assertRaises(AccessError):
                Flow.with_user(user).create({'name': 'x', 'kind': 'request', 'level_ids': [self.level()]})
        self.flow.with_user(self.admin).write({'name': 'renamed'})
        self.assertEqual(self.flow.name, 'renamed')

    def test_administrator_group(self):
        group = 'approval_management_community.approval_management_community_group_administrator'
        self.assertTrue(self.env.ref('base.user_admin').has_group(group))
        self.assertFalse(self.requester.has_group(group))

    def test_request_visibility(self):
        Request = self.env['approval.management.request']
        for user in (self.requester, self.approver, self.admin):
            self.assertIn(self.request, Request.with_user(user).search([]))
        for user in (self.outsider, self.director):
            self.assertNotIn(self.request, Request.with_user(user).search([]))
            with self.assertRaises(AccessError):
                self.request.with_user(user).read(['subject'])
            with self.assertRaises(AccessError):
                self.request.sudo().approver_ids.with_user(user).read(['state'])

    def test_outsider_cannot_act(self):
        for method in ('action_approve', 'action_withdraw', 'action_run_again', 'action_submit',
                       'action_reset_to_draft', 'action_open_document'):
            with self.assertRaises(REFUSED, msg=method):
                self.rpc(self.outsider, 'approval.management.request', method, self.request.ids)
        for for_others in (False, True):
            with self.assertRaises(AccessError):
                self.decide(self.request, self.outsider, 'approved', 'r', for_others=for_others)
        with self.assertRaises(AccessError):
            self.request.with_user(self.outsider).message_post(body='x')
        self.assertUntouched()

    def test_outsider_learns_no_names_from_the_decision_window(self):
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard = self.env['approval.management.decision'].with_user(self.outsider).create(
                {'request_id': self.request.id, 'reason': 'r'})
            self.env.invalidate_all()
            text = wizard.read(['awaited_text'])[0]['awaited_text']
            if not text:
                raise AccessError('nothing disclosed')

    def test_portal_has_nothing(self):
        for model in ('approval.management.request', 'approval.management.flow', 'approval.management.approver',
                      'approval.management.level', 'approval.management.decision'):
            with self.assertRaises(AccessError, msg=model):
                self.env[model].with_user(self.portal).search([])
        with self.assertRaises(AccessError):
            self.env['approval.management.request'].with_user(self.portal).create(
                {'flow_id': self.type.id, 'subject': 'p'})
        for method in ('action_approve', 'action_withdraw', 'action_submit'):
            with self.assertRaises(AccessError):
                self.rpc(self.portal, 'approval.management.request', method, self.request.ids)

    def test_approver_without_document_access(self):
        self.approver.group_ids = [Command.unlink(self.env.ref('base.group_partner_manager').id)]
        company = self.env['res.company'].create({'name': 'amc other'})
        record = self.partner(color=3)
        self.flow.domain = "[('color', '>', 1)]"
        self.click(self.requester, record)
        request = self.requests_of(record)
        record.company_id = company
        data = request.with_user(self.approver).read(['subject', 'key_values_html'])[0]
        self.assertIn('3', str(data['key_values_html']))
        with self.assertRaisesRegex(UserError, 'no access'):
            request.with_user(self.approver).action_open_document()
        self.assertFalse(self.env['approval.management.request'].with_user(self.approver).get_document_status(
            'res.partner', record.id))
