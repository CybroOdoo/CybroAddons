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
"""F6, F7, F14 and F15: the panel on the document, the To Approve list, deciding for others, approving several."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install')
class TestPanelAndList(ApprovalCommon):

    def setUp(self):
        super().setUp()
        self.make_flow(levels=[self.level(name='Lead', sequence=1), self.level(self.director, name='Boss', sequence=2)])
        self.record = self.partner()
        self.click(self.requester, self.record)
        self.request = self.requests_of(self.record)

    def panel(self, user, record=None):
        return self.env['approval.management.request'].with_user(user).get_document_status(
            'res.partner', (record or self.record).id)

    def test_panel(self):
        self.assertFalse(self.panel(self.requester, self.partner()))
        data, = self.panel(self.requester)
        self.assertEqual([level['name'] for level in data['levels']], ['Lead', 'Boss'])
        self.assertEqual((data['can_decide'], data['can_withdraw']), (False, True))
        data, = self.panel(self.approver)
        self.assertEqual((data['can_decide'], data['can_withdraw']), (True, False))
        data, = self.panel(self.director)
        self.assertEqual((data['can_decide'], data['can_withdraw']), (False, False))
        self.approve(self.request, self.approver)
        data, = self.panel(self.requester)
        self.assertEqual([level['state'] for level in data['levels']], ['approved', 'pending'])
        self.assertIn('Amc_Approver', data['levels'][0]['users'])
        self.assertFalse(self.panel(self.portal))

    def test_panel_gone_after_withdrawal(self):
        self.request.with_user(self.requester).action_withdraw()
        self.assertFalse(self.panel(self.requester))

    def to_approve(self, user):
        action = self.env.ref('approval_management_community.approval_management_request_menu_to_approve').action
        from ast import literal_eval
        domain = literal_eval(action.domain.replace('uid', str(user.id)))
        return self.env['approval.management.request'].with_user(user).search(domain)

    def test_to_approve_shows_only_what_can_be_decided_now(self):
        self.assertIn(self.request, self.to_approve(self.approver))
        self.assertNotIn(self.request, self.to_approve(self.director))
        self.assertNotIn(self.request, self.to_approve(self.requester))
        self.approve(self.request, self.approver)
        self.assertNotIn(self.request, self.to_approve(self.approver))
        self.assertIn(self.request, self.to_approve(self.director))

    def test_to_approve_is_first_menu(self):
        root = self.env.ref('approval_management_community.approval_management_menu_root')
        self.assertEqual(
            root.child_id.sorted('sequence')[0],
            self.env.ref('approval_management_community.approval_management_request_menu_to_approve'))

    def test_open_document(self):
        action = self.request.with_user(self.approver).action_open_document()
        self.assertEqual((action['res_model'], action['res_id']), ('res.partner', self.record.id))

    def test_administrator_decides_for_someone(self):
        with self.assertRaises((AccessError, UserError)):
            self.decide(self.request, self.director, 'approved', 'r', for_others=True)
        with self.assertRaises(UserError):
            self.decide(self.request, self.admin, 'approved', ' ', for_others=True)
        self.decide(self.request, self.admin, 'approved', 'on holiday', for_others=True)
        self.assertEqual(self.lines(self.request).mapped('state'), ['approved', 'pending'])
        self.assertEqual(self.lines(self.request)[0].decided_by_id, self.admin)
        history = self.history(self.request)
        self.assertIn('on holiday', history)
        self.assertIn('Amc_Approver', history)
        self.decide(self.request, self.admin, 'rejected', 'stop', for_others=True)
        self.assertEqual(self.request.state, 'rejected')

    def test_administrator_is_not_approver_by_himself(self):
        with self.assertRaises(AccessError):
            self.approve(self.request, self.admin)


@tagged('post_install', '-at_install')
class TestOwnDecisionForOthers(ApprovalCommon):

    def test_not_on_own_request(self):
        self.make_flow()
        record = self.partner()
        self.click(self.admin, record)
        request = self.requests_of(record)
        with self.assertRaises(UserError):
            self.decide(request, self.admin, 'approved', 'r', for_others=True)
        self.assertEqual(request.state, 'pending')


@tagged('post_install', '-at_install')
class TestApproveSeveral(ApprovalCommon):

    def test_one_failure_does_not_stop_the_rest(self):
        self.make_flow(domain="[('color', '>', 0)]")
        records = self.partner('one', color=1) + self.partner('two', color=1) + self.partner('three', color=1)
        self.click(self.requester, records)
        requests = self.requests_of(records)
        requests[0].with_user(self.requester).action_withdraw()
        records[2].color = 5
        answer = requests.with_user(self.approver).action_approve_selected()
        self.assertEqual(requests.mapped('state'), ['withdrawn', 'approved', 'pending'])
        self.assertTrue(records[1].comment)
        self.assertFalse(records[2].comment)
        message = answer['params']['message']
        self.assertIn('Approved: 1 of 3', message)
        self.assertIn('one', message)
        self.assertIn('three', message)

    def test_outsider_approves_nothing(self):
        self.make_flow()
        records = self.partner('one') + self.partner('two')
        self.click(self.requester, records)
        requests = self.requests_of(records)
        self.env.invalidate_all()
        message = ''
        try:
            with self.env.cr.savepoint():
                message = requests.with_user(self.outsider).action_approve_selected()['params']['message']
        except AccessError:
            pass
        self.assertNotIn('Stamp: one', message)
        self.assertEqual(requests.mapped('state'), ['pending', 'pending'])
