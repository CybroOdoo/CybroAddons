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
"""F5: the same click through the web client, the Action menu, XML-RPC, JSON-RPC and JSON-2."""
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import get_db_name
from odoo.tools import mute_logger

from .common import ARCHIVE, PASSWORD, ApprovalData


@tagged('post_install', '-at_install')
class TestEntryPoints(ApprovalData, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_approval_data()

    def setUp(self):
        super().setUp()
        self.make_flow(key=ARCHIVE)
        self.make_flow()
        self.records = self.partner('A') + self.partner('B')

    def assertHeld(self, record=None, state='method'):
        record = record or self.records[0]
        self.env.invalidate_all()
        self.assertTrue(record.active)
        self.assertFalse(record.comment)
        request = self.requests_of(record)
        self.assertRecordValues(request, [{'state': 'pending', 'requester_id': self.requester.id}])
        return request

    def approve_and_check_archived(self, request):
        self.approve(request, self.approver)
        self.env.invalidate_all()
        self.assertFalse(self.records[0].active)

    def web(self, route, **params):
        self.authenticate(self.requester.login, PASSWORD)
        return self.make_jsonrpc_request(route, params)

    def test_web_call_kw(self):
        answer = self.web('/web/dataset/call_kw/res.partner/action_archive', model='res.partner',
                          method='action_archive', args=[self.records[0].ids], kwargs={})
        self.assertEqual(answer['tag'], 'display_notification')
        self.approve_and_check_archived(self.assertHeld())

    def test_web_call_button(self):
        answer = self.web('/web/dataset/call_button/res.partner/action_archive', model='res.partner',
                          method='action_archive', args=[self.records[0].ids], kwargs={'context': {}})
        self.assertEqual(answer['tag'], 'display_notification')
        self.approve_and_check_archived(self.assertHeld())

    def test_web_action_run(self):
        record = self.records[0]
        answer = self.web('/web/action/run', action_id=self.stamp.id, context={
            'active_model': 'res.partner', 'active_id': record.id, 'active_ids': record.ids})
        self.assertEqual(answer['tag'], 'display_notification')
        request = self.assertHeld()
        self.approve(request, self.approver)
        self.env.invalidate_all()
        self.assertTrue(record.comment)

    def test_web_server_action_run_through_call_kw(self):
        record = self.records[0]
        self.web('/web/dataset/call_kw/ir.actions.server/run', model='ir.actions.server', method='run',
                 args=[[self.stamp.id]], kwargs={'context': {
                     'active_model': 'res.partner', 'active_ids': record.ids}})
        self.assertHeld()

    def test_web_non_matching_call_goes_through(self):
        self.web('/web/dataset/call_kw/res.partner/action_unarchive', model='res.partner',
                 method='action_unarchive', args=[self.records[0].ids], kwargs={})
        self.assertFalse(self.requests_of(self.records[0]))

    # Odoo announces on every call that these two routes end in Odoo 22; the module covers them until then
    @mute_logger('odoo.addons.rpc.controllers.xmlrpc')
    def execute_kw(self, model, method, *args, **kwargs):
        return self.xmlrpc_object.execute_kw(
            get_db_name(), self.requester.id, PASSWORD, model, method, list(args), kwargs)

    def test_xmlrpc(self):
        answer = self.execute_kw('res.partner', 'action_archive', self.records[0].ids)
        self.assertEqual(answer['tag'], 'display_notification')
        self.approve_and_check_archived(self.assertHeld())

    def test_xmlrpc_server_action(self):
        record = self.records[0]
        self.execute_kw('ir.actions.server', 'run', [self.stamp.id],
                        context={'active_model': 'res.partner', 'active_ids': record.ids})
        self.assertHeld()

    def test_xmlrpc_write_of_status_refused(self):
        self.execute_kw('res.partner', 'action_archive', self.records[0].ids)
        request = self.assertHeld()
        from xmlrpc.client import Fault
        with mute_logger('odoo.addons.rpc.controllers.xmlrpc'), self.assertRaises(Fault):
            self.execute_kw('approval.management.request', 'write', request.ids, {'state': 'approved'})
        self.assertHeld()

    @mute_logger('odoo.addons.rpc.controllers.jsonrpc')
    def jsonrpc(self, model, method, *args, **kwargs):
        response = self.url_open('/jsonrpc', json={'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
            'service': 'object', 'method': 'execute_kw',
            'args': [get_db_name(), self.requester.id, PASSWORD, model, method, list(args), kwargs]}})
        data = response.json()
        self.assertNotIn('error', data)
        return data['result']

    def test_jsonrpc(self):
        answer = self.jsonrpc('res.partner', 'action_archive', self.records[0].ids)
        self.assertEqual(answer['tag'], 'display_notification')
        self.approve_and_check_archived(self.assertHeld())

    def json2(self, model, method, body):
        key = self.env(user=self.requester)['res.users.apikeys']._generate(
            'rpc', 'amc', fields.Datetime.now() + timedelta(days=1))
        response = self.url_open('/json/2/%s/%s' % (model, method), json=body,
                                 headers={'Authorization': 'bearer %s' % key})
        self.assertEqual(response.status_code, 200, response.text[:500])
        return response.json()

    def test_json2(self):
        answer = self.json2('res.partner', 'action_archive', {'ids': self.records[0].ids})
        self.assertEqual(answer['tag'], 'display_notification')
        self.approve_and_check_archived(self.assertHeld())

    def test_json2_server_action(self):
        record = self.records[0]
        self.json2('ir.actions.server', 'run', {
            'ids': [self.stamp.id], 'context': {'active_model': 'res.partner', 'active_ids': record.ids}})
        self.assertHeld()

    def test_json2_single_id_and_selection(self):
        self.json2('res.partner', 'action_archive', {'ids': self.records.ids})
        self.env.invalidate_all()
        self.assertEqual(self.records.mapped('active'), [True, True])
        self.assertEqual(len(self.requests_of(self.records)), 2)

    def test_session_tells_models_to_internal_users_only(self):
        self.authenticate(self.requester.login, PASSWORD)
        info = self.make_jsonrpc_request('/web/session/get_session_info', {})
        self.assertIn('res.partner', info['approval_management_models'])
        self.authenticate(self.portal.login, PASSWORD)
        info = self.make_jsonrpc_request('/web/session/get_session_info', {})
        self.assertNotIn('approval_management_models', info)
