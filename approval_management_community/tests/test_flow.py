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
"""F1 and F3: the flow form, its checks, the offered buttons, conditions and priority."""
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import ARCHIVE, ApprovalCommon


@tagged('post_install', '-at_install')
class TestFlowForm(ApprovalCommon):

    def options(self, user=None, model=None):
        return dict(self.env['approval.management.flow'].with_user(user or self.admin).get_button_options(
            (model or self.partner_model).id))

    def test_buttons_offered_by_label_and_place(self):
        options = self.options()
        self.assertEqual(options.get(self.STAMP), 'Stamp (Action menu)')
        self.assertIn('Archive It', options[ARCHIVE])
        self.assertIn('form', options[ARCHIVE])
        self.assertFalse([label for label in options.values() if 'action_' in label], "technical names shown")

    def test_window_only_buttons_not_offered(self):
        window = self._server_action('Open Countries', """action = {
            'type': 'ir.actions.act_window', 'res_model': 'res.country', 'view_mode': 'list'}""")
        opener = self._server_action('Open Company Action', "action = records.open_commercial_entity()")
        options = self.options()
        self.assertNotIn('method:open_commercial_entity', options)
        self.assertNotIn('action:%d' % opener.id, options)
        self.assertNotIn('action:%d' % window.id, options, 'an Action menu entry that only opens a window is offered')

    def test_button_options_for_administrator_only(self):
        with self.assertRaises(AccessError):
            self.options(user=self.requester)

    def test_flow_needs_document_and_existing_button(self):
        with self.assertRaises(ValidationError):
            self.make_flow(model_id=False)
        with self.assertRaises(ValidationError):
            self.make_flow(key='method:unlink')
        with self.assertRaises(ValidationError):
            self.make_flow(key='method:no_such_method')

    def test_flow_without_level_cannot_be_active(self):
        with self.assertRaises(ValidationError):
            self.make_flow(levels=[])
        flow = self.make_flow(levels=[], active=False)
        with self.assertRaises(ValidationError):
            flow.with_user(self.admin).active = True

    def test_removing_last_level_of_active_flow_refused(self):
        flow = self.make_flow()
        with self.assertRaises(ValidationError):
            flow.with_user(self.admin).write({'level_ids': [Command.clear()]})

    def test_level_nobody_can_approve(self):
        archived = self.outsider
        archived.action_archive()
        group = self.env['res.groups'].create({'name': 'amc empty group'})
        for level in (
            self.level(users=self.env['res.users']),
            self.level(users=archived),
            self.level(users=self.portal),
            self.level(approver_type='group', group_id=group.id),
            self.level(approver_type='group'),
            self.level(approver_type='field'),
        ):
            # ValueError: the ORM already refuses to link a portal or archived user
            with self.assertRaises((ValidationError, ValueError)), self.env.cr.savepoint():
                self.make_flow(levels=[level])

    def test_field_level_refused_on_request_flow(self):
        field = self.env['ir.model.fields']._get('approval.management.request', 'requester_id')
        with self.assertRaises(ValidationError):
            self.make_request_flow(levels=[self.level(approver_type='field', user_field_id=field.id)])

    def test_invalid_condition_refused(self):
        for text in ("[('no_such_field', '=', 1)]", "not a domain"):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.make_flow(domain=text)
        with self.assertRaises(ValidationError):
            self.make_flow(levels=[self.level(domain="[('no_such_field', '=', 1)]")])

    def test_sentence(self):
        flow = self.make_flow(levels=[
            self.level(name='Lead', sequence=1), self.level(self.director, name='Director', sequence=2)])
        sentence = flow.summary
        for part in ('Stamp', 'Contact', 'Amc_Approver', 'Amc_Director', ', then ', 'runs by itself'):
            self.assertIn(part, sentence)
        self.assertLess(sentence.index('Amc_Approver'), sentence.index('Amc_Director'))
        flow.domain = "[('color', '>', 5)]"
        self.assertIn('matches the condition', flow.summary)
        request_flow = self.make_request_flow()
        self.assertIn('Travel', request_flow.summary)

    def test_what_needs_approval_is_fixed_once_used(self):
        flow = self.make_flow()
        flow.with_user(self.admin).write({'button_key': ARCHIVE})
        flow.with_user(self.admin).write({'button_key': self.STAMP})
        self.click(self.requester, self.partner())
        with self.assertRaises(UserError):
            flow.with_user(self.admin).write({'button_key': ARCHIVE})
        with self.assertRaises(UserError):
            flow.with_user(self.admin).unlink()
        flow.with_user(self.admin).active = False
        self.assertFalse(flow.active)

    def test_unused_flow_can_be_deleted(self):
        flow = self.make_flow()
        flow.with_user(self.admin).unlink()
        self.assertFalse(flow.exists())


@tagged('post_install', '-at_install')
class TestFlowCondition(ApprovalCommon):

    def test_document_not_matching_runs_normally(self):
        self.make_flow(domain="[('color', '>', 5)]")
        small, large = self.partner(color=1), self.partner(color=9)
        self.click(self.requester, small)
        self.assertEqual(str(small.comment), '<p>stamped</p>')
        self.assertFalse(self.requests_of(small))
        self.click(self.requester, large)
        self.assertFalse(large.comment)
        self.assertEqual(self.requests_of(large).state, 'pending')

    def test_first_matching_flow_applies(self):
        low = self.make_flow(name='Low priority', sequence=20, levels=[self.level(self.director)])
        high = self.make_flow(name='High priority', sequence=5, domain="[('color', '>', 5)]")
        large, small = self.partner(color=9), self.partner(color=1)
        self.click(self.requester, large)
        self.click(self.requester, small)
        self.assertEqual(self.requests_of(large).flow_id, high)
        self.assertEqual(self.requests_of(small).flow_id, low)

    def test_archived_flow_holds_nothing_new_and_keeps_running_ones(self):
        flow = self.make_flow()
        held, fresh = self.partner(), self.partner()
        self.click(self.requester, held)
        flow.active = False
        self.click(self.requester, fresh)
        self.assertTrue(fresh.comment)
        self.click(self.requester, held)
        self.assertFalse(held.comment, "a running request must still hold its document")
        self.approve(self.requests_of(held), self.approver)
        self.assertTrue(held.comment)

    def test_later_flow_change_leaves_running_request(self):
        flow = self.make_flow()
        record = self.partner()
        self.click(self.requester, record)
        flow.level_ids.user_ids = self.director
        request = self.requests_of(record)
        self.assertEqual(self.lines(request).user_id, self.approver)
