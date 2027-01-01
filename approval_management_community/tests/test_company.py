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
"""Two companies: flows, approvers and requests stay in their company."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.service import model as service_model
from odoo.tests import tagged

from .common import GROUP, PASSWORD, ApprovalCommon
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestCompanies(ApprovalCommon):

    def setUp(self):
        super().setUp()
        self.company_a = self.env.company
        self.company_b = self.env['res.company'].create({'name': 'amc company B'})
        self.user_b = new_test_user(
            self.env, login='amc_user_b', groups='base.group_user,base.group_partner_manager,%s' % GROUP,
            password=PASSWORD, company_id=self.company_b.id, company_ids=[Command.set(self.company_b.ids)])

    def test_flow_of_one_company(self):
        self.make_flow(company_id=self.company_a.id)
        record_a = self.partner(company_id=self.company_a.id)
        record_b = self.partner(company_id=self.company_b.id)
        self.click(self.requester, record_a)
        self.assertEqual(self.requests_of(record_a).company_id, self.company_a)
        self.click(self.user_b, record_b)
        self.assertTrue(record_b.comment)
        self.assertFalse(self.requests_of(record_b))

    def test_shared_document_follows_current_company(self):
        self.make_flow(company_id=self.company_a.id)
        record = self.partner()
        self.click(self.user_b, record, context={'allowed_company_ids': self.company_b.ids})
        self.assertTrue(record.comment)

    def test_request_hidden_from_other_company(self):
        self.make_flow()
        record = self.partner(company_id=self.company_a.id)
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.assertNotIn(request, self.env['approval.management.request'].with_user(self.user_b).search([]))
        with self.assertRaises(AccessError):
            request.with_user(self.user_b).read(['subject'])
        with self.assertRaises(AccessError):
            request.with_user(self.user_b).action_withdraw()
        with self.assertRaises((AccessError, UserError)):
            self.decide(request, self.user_b, 'approved', 'r', for_others=True)

    def test_approver_of_other_company_not_asked(self):
        self.make_flow(levels=[self.level(self.approver + self.user_b)])
        record = self.partner(company_id=self.company_a.id)
        self.click(self.requester, record)
        self.assertEqual(self.lines(self.requests_of(record)).user_id, self.approver)

    def test_flow_hidden_from_other_company(self):
        flow = self.make_flow(company_id=self.company_a.id)
        self.assertNotIn(flow, self.env['approval.management.flow'].with_user(self.user_b).search([]).sudo())

    def test_request_type_of_other_company(self):
        flow = self.env['approval.management.flow'].sudo().create({
            'name': 'B only', 'kind': 'request', 'company_id': self.company_b.id, 'level_ids': [self.level()]})
        with self.assertRaises((AccessError, UserError)):
            self.env['approval.management.request'].with_user(self.requester).create(
                {'flow_id': flow.id, 'subject': 's'})

    def test_foreign_company_in_context_is_refused(self):
        self.make_flow()
        record = self.partner(company_id=self.company_a.id)
        with self.assertRaises(AccessError):
            self.click(self.requester, record, context={'allowed_company_ids': self.company_b.ids})

    def write_as_b(self, record, vals):
        with self.env.cr.savepoint():
            service_model.call_kw(
                self.env[record._name].with_user(self.user_b), 'write', [record.ids, vals], {'context': {}})

    def flow_b(self):
        return self.env['approval.management.flow'].with_user(self.user_b).create({
            'name': 'B', 'kind': 'request', 'company_id': self.company_b.id, 'level_ids': [self.level()]}).sudo()

    def test_level_not_moved_into_flow_of_the_other_company(self):
        flow_a = self.make_request_flow(company_id=self.company_a.id)
        flow_b = self.flow_b()
        level = flow_b.level_ids
        with self.assertRaises(AccessError):
            self.write_as_b(level, {'flow_id': flow_a.id})
        with self.assertRaises(AccessError):
            self.write_as_b(flow_b, {'level_ids': [Command.update(level.id, {'flow_id': flow_a.id})]})
        self.assertEqual(level.flow_id, flow_b)

    def test_flow_not_handed_to_the_other_company(self):
        flow_b = self.flow_b()
        with self.assertRaises(AccessError):
            self.write_as_b(flow_b, {'company_id': self.company_a.id})
        self.assertEqual(flow_b.company_id, self.company_b)
