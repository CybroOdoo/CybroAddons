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
"""Regression tests of fix round 1: one class per concern, named after the items of the fix list."""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.service import model as service_model
from odoo.tests import tagged
from odoo.tests.common import new_test_user
from odoo.tools import SQL, mute_logger

from .common import ARCHIVE, GROUP, PASSWORD, ApprovalCommon

LOG = 'odoo.addons.approval_management_community.models.approval_management_request'
POPUP = "action = {'type': 'ir.actions.act_window', 'res_model': 'res.country', 'view_mode': 'form', 'target': 'new'}"


class FixCommon(ApprovalCommon):

    def action_flow(self, code, **vals):
        action = self._server_action('Act', code)
        flow = self.make_flow(key='action:%d' % action.id, **vals)
        return action, flow

    def hold(self, action, record, user=None):
        self.run_action(user or self.requester, action, record)
        return self.requests_of(record)[-1:]

    def rpc(self, user, model, method, *args, context=None, **kwargs):
        return service_model.call_kw(
            self.env[model].with_user(user), method, list(args), {**kwargs, 'context': context or {}})

    def second_company(self):
        return self.env['res.company'].create({'name': 'amc company B'})


@tagged('post_install', '-at_install')
class TestPersonalDefaults(FixCommon):
    """R1."""

    VALUES = {'state': 'approved', 'run_state': 'done', 'revision': 7, 'document_name': 'forged', 'kind': 'button'}

    def set_defaults(self, model, values):
        for name, value in values.items():
            try:
                with self.env.cr.savepoint():
                    self.rpc(self.requester, 'ir.default', 'set', model, name, value, user_id=True)
            except (AccessError, UserError, ValidationError):
                pass

    def test_personal_defaults_do_not_fill_requests(self):
        self.set_defaults('approval.management.request', {**self.VALUES, 'requester_id': self.director.id})
        self.set_defaults('approval.management.approver', {
            'state': 'approved', 'decided_by_id': self.requester.id, 'reason': 'forged'})
        self.assertTrue(self.env['ir.default'].sudo().search_count([('user_id', '=', self.requester.id)]),
                        'the defaults must exist, or this test proves nothing')
        self.make_flow()
        record = self.partner()
        self.click(self.requester, record)
        request = self.requests_of(record)
        self.assertRecordValues(request, [{
            'state': 'pending', 'run_state': False, 'requester_id': self.requester.id, 'document_name': 'Document'}])
        self.assertRecordValues(self.lines(request), [{'state': 'pending', 'decided_by_id': False, 'reason': False}])
        self.assertFalse(record.comment)

    def test_personal_defaults_do_not_fill_drafts(self):
        flow = self.make_request_flow()
        self.set_defaults('approval.management.request', self.VALUES)
        new_id = self.rpc(self.requester, 'approval.management.request', 'create',
                          [{'flow_id': flow.id, 'subject': 's'}])
        new = self.env['approval.management.request'].sudo().browse(new_id)
        self.assertRecordValues(new, [{
            'state': 'draft', 'run_state': False, 'kind': 'request', 'document_name': False}])

    def test_forged_request_is_not_shown_on_a_document(self):
        flow = self.make_request_flow()
        record = self.partner()
        self.env['approval.management.request'].sudo().create({
            'flow_id': flow.id, 'subject': 's', 'res_model': 'res.partner', 'res_id': record.id, 'state': 'approved'})
        self.assertFalse(self.env['approval.management.request'].with_user(self.requester).get_document_status(
            'res.partner', record.id))


@tagged('post_install', '-at_install')
class TestCompanySwitcher(FixCommon):
    """R2 and R18."""

    def setUp(self):
        super().setUp()
        self.company_a = self.env.company
        self.company_b = self.second_company()
        self.requester.company_ids = [Command.link(self.company_b.id)]
        self.make_flow(company_id=self.company_a.id)

    def test_all_active_companies_count_for_a_shared_document(self):
        record = self.partner()
        self.click(self.requester, record, context={
            'allowed_company_ids': [self.company_b.id, self.company_a.id]})
        self.assertFalse(record.comment)
        self.assertEqual(self.requests_of(record).company_id, self.company_a)

    def test_only_the_other_company_active(self):
        record = self.partner()
        self.click(self.requester, record, context={'allowed_company_ids': self.company_b.ids})
        self.assertTrue(record.comment)

    def test_company_of_the_document_wins_over_the_switcher(self):
        record = self.partner(company_id=self.company_a.id)
        self.click(self.requester, record, context={
            'allowed_company_ids': [self.company_b.id, self.company_a.id]})
        self.assertEqual(self.requests_of(record).company_id, self.company_a)


@tagged('post_install', '-at_install')
class TestBrokenLevels(FixCommon):
    """R3 and R4."""

    def test_flow_left_without_level(self):
        flow = self.make_flow()
        flow.level_ids.unlink()
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'has no level'):
            self.click(self.requester, record)
        self.assertFalse(record.comment)

    DEFINITION = [{'name': 'amount', 'type': 'float', 'string': 'Amount'}]

    def amount_flow(self):
        return self.make_request_flow(request_properties_definition=self.DEFINITION, levels=[
            self.level(sequence=1),
            self.level(self.director, sequence=2, domain="[('request_properties.amount', '>', 100)]")])

    def test_unknown_request_field_refused(self):
        with self.assertRaises(ValidationError):
            self.make_request_flow(levels=[self.level(domain="[('request_properties.nothing', '>', 1)]")])

    def test_field_used_by_a_condition_cannot_be_removed(self):
        flow = self.amount_flow()
        with self.assertRaises(ValidationError):
            flow.with_user(self.admin).write({'request_properties_definition': []})

    def test_field_removed_from_the_request_form_does_not_drop_a_level(self):
        flow = self.amount_flow()
        request = self.env['approval.management.request'].with_user(self.admin).create(
            {'flow_id': flow.id, 'subject': 's', 'request_properties': {'amount': 500.0}})
        try:
            with self.env.cr.savepoint():
                request.write({'request_properties': [
                    {**self.DEFINITION[0], 'value': 500.0, 'definition_changed': True, 'definition_deleted': True}]})
                self.env.invalidate_all()
                request.action_submit()
        except (UserError, AccessError, ValidationError):
            return
        self.assertIn(self.director, self.lines(request).user_id, 'the director level was silently skipped')


@tagged('post_install', '-at_install')
class TestUserFieldRemoved(FixCommon):
    """R3. The field is taken away as the database does it (set null), without rebuilding the registry."""

    def test_user_field_removed(self):
        field = self.env['ir.model.fields']._get('res.partner', 'user_id')
        flow = self.make_flow(levels=[self.level(approver_type='field', user_field_id=field.id)])
        self.assertEqual(flow.level_ids._fields['user_field_id'].ondelete, 'set null')
        query = SQL("UPDATE approval_management_level SET user_field_id = NULL WHERE flow_id = %s", flow.id)
        self.env.cr.execute(query)
        self.env.invalidate_all()
        record = self.partner(user_id=self.approver.id)
        with self.assertRaisesRegex(UserError, 'no longer exists'):
            self.click(self.requester, record)
        self.assertFalse(record.comment)


@tagged('post_install', '-at_install')
class TestDocumentTypeRemoved(FixCommon):
    """R6 and N4. The clean-up of ``ir.model`` is run on Contacts, without really removing the document type."""

    def test_history_stays_when_a_document_type_is_removed(self):
        self.assertEqual(self.env['approval.management.flow']._fields['model_id'].ondelete, 'set null')
        action, flow = self.action_flow("raise UserError('no') if record.name == 'fail' else None")
        waiting, failing = self.partner('ok'), self.partner('fail')
        requests = self.hold(action, waiting) + self.hold(action, failing)
        self.approve(requests[1], self.approver)
        self.assertEqual(requests[1].run_state, 'failed')
        self.partner_model._unlink_archive_approval_flows()
        self.assertFalse(flow.active)
        self.assertEqual(requests.exists(), requests)
        self.assertEqual(requests.mapped('state'), ['withdrawn', 'withdrawn'])
        self.assertFalse(self.todos(requests[0]))


@tagged('post_install', '-at_install')
class TestHistorySurvives(FixCommon):
    """R5, R6 and N4."""

    def test_requests_of_another_company_protect_the_flow(self):
        company_b = self.second_company()
        user_b = new_test_user(
            self.env, login='amc_fix_b', groups='base.group_user,base.group_partner_manager', password=PASSWORD,
            company_id=company_b.id, company_ids=[Command.set(company_b.ids)])
        self.approver.company_ids = [Command.link(company_b.id)]
        flow = self.make_flow()
        record = self.partner(company_id=company_b.id)
        self.click(user_b, record)
        self.env.invalidate_all()
        as_admin = flow.with_user(self.admin)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            as_admin.write({'button_key': ARCHIVE})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            as_admin.unlink()
        self.assertTrue(self.requests_of(record))

    def test_run_again_on_a_missing_document_closes(self):
        action, _flow = self.action_flow("raise UserError('no')")
        record = self.partner()
        request = self.hold(action, record)
        self.approve(request, self.approver)
        record.unlink()
        request.with_user(self.requester).action_run_again()
        self.assertEqual(request.state, 'withdrawn')
        self.assertNotIn('res.partner', str(request.run_message or ''))


@tagged('post_install', '-at_install')
class TestDailyCleanUp(FixCommon):

    def test_requests_of_deleted_documents_are_closed(self):
        popup, _flow = self.action_flow(POPUP)
        broken, _flow = self.action_flow("raise UserError('no')")
        records = {name: self.partner(name) for name in ('pending', 'failed', 'question', 'used', 'kept')}
        pending = self.hold(popup, records['pending'])
        failed = self.hold(broken, records['failed'])
        question = self.hold(popup, records['question'])
        used = self.hold(popup, records['used'])
        kept = self.hold(popup, records['kept'])
        for request in (failed, question, used):
            self.approve(request, self.approver)
        self.hold(popup, records['used'])
        self.assertTrue(used.pass_date)
        for name in ('pending', 'failed', 'question', 'used'):
            records[name].unlink()
        self.env['approval.management.request']._gc_requests_without_document()
        self.env.invalidate_all()
        self.assertEqual((pending + failed + question).mapped('state'), ['withdrawn'] * 3)
        self.assertFalse(self.todos(pending))
        self.assertEqual((used.state, used.run_state), ('approved', 'done'))
        self.assertEqual(kept.state, 'pending')
        self.assertTrue(self.todos(kept))


@tagged('post_install', '-at_install')
class TestGroupedFields(FixCommon):
    """R8."""

    def test_values_of_restricted_fields_are_never_shown(self):
        self.patch(self.env['res.partner']._fields['ref'], 'groups', 'base.group_system')
        self.make_flow(domain="[('ref', '!=', False)]")
        record = self.partner(ref='SECRET-1')
        self.click(self.requester, record)
        request = self.requests_of(record)
        for user in (self.requester, self.approver):
            self.assertNotIn('SECRET', str(request.with_user(user).read(['key_values_html'])))
            with self.assertRaises(AccessError):
                request.with_user(user).read(['key_values'])
        record.ref = 'SECRET-2'
        answer = self.approve(request, self.approver)
        self.assertEqual(request.state, 'pending', 'a restricted value must still be compared')
        self.assertNotIn('SECRET', answer['params']['message'])
        self.assertNotIn('SECRET', self.history(request))


@tagged('post_install', '-at_install')
class TestWhoMayClick(FixCommon):
    """R9."""

    def test_reader_cannot_create_a_request(self):
        reader = new_test_user(self.env, login='amc_reader', groups='base.group_user', password=PASSWORD)
        self.make_flow()
        record = self.partner()
        self.assertTrue(record.with_user(reader).has_access('read'))
        with self.assertRaises(AccessError):
            self.click(reader, record)
        self.assertFalse(self.requests_of(record))

    def test_click_of_someone_else_replaces_a_failed_request(self):
        action, _flow = self.action_flow("if not record.ref:\n    raise UserError('no')")
        record = self.partner()
        request = self.hold(action, record)
        self.approve(request, self.approver)
        self.run_action(self.outsider, action, record)
        self.assertEqual(request.state, 'withdrawn')
        new = self.requests_of(record)[-1]
        self.assertEqual((new.state, new.requester_id), ('pending', self.outsider))


@tagged('post_install', '-at_install')
class TestServerActionDocuments(FixCommon):
    """R10."""

    def test_another_active_model_is_refused(self):
        action, _flow = self.action_flow(
            "env['res.partner'].browse(env.context.get('active_ids')).write({'comment': 'x'})")
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'can only be started from'):
            self.run_action(self.requester, action, record, context={'active_model': 'res.country'})
        self.assertFalse(record.comment)

    def test_method_flow_with_another_active_model(self):
        self.make_flow(key=ARCHIVE)
        action = self._server_action(
            'Sneaky', "env['res.partner'].browse(env.context.get('active_ids')).action_archive()")
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'can only be started from'):
            self.run_action(self.requester, action, record, context={'active_model': 'res.country'})
        self.assertTrue(record.active)


@tagged('post_install', '-at_install')
class TestRunErrors(FixCommon):
    """R11."""

    def test_arguments_that_do_not_fit_are_refused_at_the_click(self):
        self.make_flow(key=ARCHIVE)
        record = self.partner()
        with self.assertRaisesRegex(UserError, 'does not fit'):
            service_model.call_kw(self.env['res.partner'].with_user(self.requester), 'action_archive',
                                  [record.ids], {'nothing': 1})
        self.assertFalse(self.requests_of(record))

    @mute_logger(LOG)
    def test_any_error_keeps_the_approvals_and_the_others_go_on(self):
        def action_archive(records):
            if records.name == 'boom':
                raise KeyError('secret internals')
            records.write({'active': False})

        self.patch(type(self.env['res.partner']), 'action_archive', action_archive)
        self.make_flow(key=ARCHIVE)
        records = self.partner('boom') + self.partner('fine')
        self.call(self.requester, records)
        requests = self.requests_of(records)
        requests.with_user(self.approver).action_approve_selected()
        self.assertEqual(requests.mapped('state'), ['approved', 'approved'])
        self.assertEqual(requests.mapped('run_state'), ['failed', 'done'])
        self.assertNotIn('secret internals', requests[0].run_message)
        self.assertFalse(records[1].active)


@tagged('post_install', '-at_install')
class TestSubmittedFiles(FixCommon):
    """R12."""

    def test_files_of_a_submitted_request_stay(self):
        flow = self.make_request_flow()
        request = self.env['approval.management.request'].with_user(self.requester).create(
            {'flow_id': flow.id, 'subject': 's'})
        Attachment = self.env['ir.attachment'].with_user(self.requester)
        first, second = [Attachment.create({
            'name': name, 'raw': b'x', 'res_model': request._name, 'res_id': request.id}) for name in ('a', 'b')]
        first.unlink()
        request.action_submit()
        for attachment in (second, second.sudo()):  # sudo: what the delete button of the chatter does
            with self.assertRaises((UserError, AccessError)), self.env.cr.savepoint():
                attachment.unlink()
        with self.assertRaises((UserError, AccessError)), self.env.cr.savepoint():
            self.rpc(self.requester, 'ir.attachment', 'write', second.ids, {'raw': 'eQ=='})
        self.assertTrue(second.exists())


@tagged('post_install', '-at_install')
class TestSeveralButtons(FixCommon):
    """R13, R15 and N1."""

    def test_panel_lists_every_unfinished_request(self):
        self.make_flow()
        self.make_flow(key=ARCHIVE)
        record = self.partner()
        self.click(self.requester, record)
        self.call(self.requester, record)
        panel = self.env['approval.management.request'].with_user(self.requester).get_document_status(
            'res.partner', record.id)
        self.assertEqual(len(panel), 2)
        self.assertEqual({item['id'] for item in panel}, set(self.requests_of(record).ids))

    def two_method_action(self):
        self.make_flow(key=ARCHIVE, sequence=1, levels=[self.level(name='Archive')])
        self.make_flow(key='method:action_unarchive', sequence=2,
                       levels=[self.level(self.director, name='Restore')])
        return self._server_action('Both', "records.action_unarchive()\nrecords.action_archive()")

    def test_action_with_two_methods_needs_every_approval(self):
        action = self.two_method_action()
        record = self.partner()
        request = self.hold(action, record)
        self.assertEqual(len(self.requests_of(record)), 1)
        self.assertEqual(set(self.lines(request).mapped('level_name')), {'Archive', 'Restore'})
        first = self.lines(request).filtered(lambda line: line.state == 'pending').user_id
        self.approve(request, first)
        self.assertTrue(record.active)
        self.approve(request, self.approver + self.director - first)
        self.assertFalse(record.active)

    def test_one_method_does_not_cover_the_action(self):
        action = self.two_method_action()
        record = self.partner()
        self.call(self.requester, record)
        self.run_action(self.requester, action, record)
        self.assertTrue(record.active)

    def two_rules(self):
        action, small = self.action_flow(
            "records.write({'comment': 'ran'})", sequence=10, domain="[('color', '<=', 5)]")
        big = self.make_flow(key='action:%d' % action.id, sequence=1, domain="[('ref', '=', 'big')]",
                             levels=[self.level(self.director)])
        return action, small, big

    def test_key_fields_of_the_other_rules_are_watched(self):
        action, small, big = self.two_rules()
        record = self.partner()
        request = self.hold(action, record)
        self.assertEqual(request.flow_id, small)
        record.ref = 'big'
        self.approve(request, self.approver)
        self.assertFalse(record.comment)
        self.assertEqual((request.state, request.flow_id), ('pending', big))
        self.assertEqual(self.lines(request).user_id, self.director)


@tagged('post_install', '-at_install')
class TestRejectAfterChange(FixCommon):
    """N3."""

    def test_rejection_does_not_look_at_changes(self):
        self.make_flow(domain="[('color', '>', 0)]")
        record = self.partner(color=1)
        self.click(self.requester, record)
        request = self.requests_of(record)
        record.color = 2
        self.decide(request, self.approver)
        self.assertEqual(request.state, 'rejected')


@tagged('post_install', '-at_install')
class TestSentWithTheClick(FixCommon):
    """R17."""

    def test_arguments_are_shown_to_the_approvers(self):
        self.make_flow(key=ARCHIVE)

        def action_archive(records, note=False):
            records.write({'active': False})

        self.patch(type(self.env['res.partner']), 'action_archive', action_archive)
        record = self.partner()
        service_model.call_kw(self.env['res.partner'].with_user(self.requester), 'action_archive',
                              [record.ids], {'note': 'hidden-extra'})
        html = self.requests_of(record).with_user(self.approver).key_values_html
        self.assertIn('Sent with the click', str(html))
        self.assertIn('hidden-extra', str(html))


@tagged('post_install', '-at_install')
class TestPopupAfterChangedState(FixCommon):
    """R14: the action changed the status of the document and then opened a window."""

    def setUp(self):
        super().setUp()
        self.requester.group_ids = [Command.link(self.env.ref('base.group_system').id)]
        self.action = self._server_action(
            'Cancel', "if record.state == 'outgoing':\n    records.write({'state': 'cancel'})\n" + POPUP,
            model='mail.mail')
        flow = self.make_flow(key='action:%d' % self.action.id, model='mail.mail')
        flow.key_field_ids = self.env['ir.model.fields']._get('mail.mail', 'state')
        self.mail = self.env['mail.mail'].create({'subject': 'amc'})
        self.request = self.hold(self.action, self.mail)
        self.answer = self.approve(self.request, self.approver)

    def panel(self):
        return self.env['approval.management.request'].with_user(self.requester).get_document_status(
            'mail.mail', self.mail.id)

    def test_work_is_kept_and_the_requester_can_finish(self):
        self.assertEqual(self.mail.state, 'cancel')
        self.assertEqual(self.request.run_state, 'question')
        self.assertTrue(self.request.pass_date)
        self.assertIn('is not finished', self.answer['params']['message'])
        result = self.run_action(self.requester, self.action, self.mail)
        self.assertEqual(result['type'], 'ir.actions.act_window', 'the pass lets the click through')
        self.assertEqual(len(self.requests_of(self.mail)), 1)

    def test_done_once_the_status_moved_after_the_pass_began(self):
        self.mail.state = 'sent'
        self.env.flush_all()
        self.assertFalse(self.request.with_user(self.requester).can_withdraw)
        self.assertIn('done', self.panel()[0]['message'])

    def test_later_key_change_starts_again(self):
        self.mail.state = 'exception'
        self.mail.invalidate_recordset()
        self.run_action(self.requester, self.action, self.mail)
        self.assertEqual(self.request.state, 'pending')

    def test_pass_ends(self):
        self.request.sudo().pass_date = fields.Datetime.now() - timedelta(hours=25)
        self.run_action(self.requester, self.action, self.mail)
        self.assertEqual(self.requests_of(self.mail).mapped('state'), ['approved', 'pending'])


@tagged('post_install', '-at_install')
class TestPopupWithoutKeyField(FixCommon):
    """Functional D6: an empty list of key values reads back as False and stopped the last approval."""

    def setUp(self):
        super().setUp()
        self.requester.group_ids = [Command.link(self.env.ref('base.group_system').id)]
        self.action = self._server_action(
            'Cancel', "records.write({'state': 'cancel'})\n" + POPUP, model='mail.mail')
        self.flow = self.make_flow(key='action:%d' % self.action.id, model='mail.mail')
        self.assertFalse(self.flow.key_field_ids, 'the flow must have no key field, or this test proves nothing')
        self.mails = self.env['mail.mail'].create([{'subject': 'one'}, {'subject': 'two'}])
        self.run_action(self.requester, self.action, self.mails)
        self.requests = self.requests_of(self.mails)
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(self.requests[0].key_values)

    def assertKept(self, requests, mails):
        self.assertEqual(requests.mapped('state'), ['approved'] * len(requests))
        self.assertEqual(requests.mapped('run_state'), ['question'] * len(requests))
        self.assertTrue(all(requests.mapped('pass_date')))
        self.assertEqual(mails.mapped('state'), ['cancel'] * len(mails))

    def test_last_approval(self):
        answer = self.approve(self.requests[0], self.approver)
        self.assertIn('is not finished', answer['params']['message'])
        self.assertKept(self.requests[0], self.mails[0])
        result = self.run_action(self.requester, self.action, self.mails[0])
        self.assertEqual(result['type'], 'ir.actions.act_window')

    def test_approve_several(self):
        self.requests.with_user(self.approver).action_approve_selected()
        self.assertKept(self.requests, self.mails)

    def test_decide_for_others(self):
        self.decide(self.requests[0], self.admin, 'approved', 'away', for_others=True)
        self.assertKept(self.requests[0], self.mails[0])


@tagged('post_install', '-at_install')
class TestEmptyValues(FixCommon):
    """Requests without key values, request fields or approvers to ask."""

    def test_request_type_without_fields(self):
        flow = self.make_request_flow()
        request = self.env['approval.management.request'].with_user(self.requester).create(
            {'flow_id': flow.id, 'subject': 's'})
        request.action_submit()
        self.approve(request, self.approver)
        self.assertEqual(request.state, 'approved')
        self.assertFalse(request.key_values_html)
        self.assertFalse(request.request_properties)

    def test_button_request_without_key_values(self):
        action, _flow = self.action_flow("if not record.ref:\n    raise UserError('no')")
        record = self.partner()
        request = self.hold(action, record)
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(request.key_values_html)
        self.approve(request, self.approver)
        record.ref = 'r'
        request.with_user(self.requester).action_run_again()
        self.assertEqual(request.run_state, 'done')
        panel = self.env['approval.management.request'].with_user(self.requester).get_document_status(
            'res.partner', record.id)
        self.assertEqual(panel[0]['state'], 'approved')


@tagged('post_install', '-at_install')
class TestContextOfTheClient(FixCommon):
    """P3: context keys that a client can send neither stop nor keep a to-do."""

    def test_todos_do_not_depend_on_the_context(self):
        for context in ({'mail_activity_automation_skip': True}, {'default_active': False}):
            flow = self.make_request_flow(levels=[self.level(sequence=1), self.level(self.director, sequence=2)])
            request = self.env['approval.management.request'].with_user(self.requester).create(
                {'flow_id': flow.id, 'subject': 's'})
            self.rpc(self.requester, request._name, 'action_submit', request.ids, context=context)
            self.assertEqual(self.todos(request).user_id, self.approver, context)
            self.rpc(self.approver, request._name, 'action_approve', request.ids, context=context)
            self.assertEqual(self.todos(request).user_id, self.director, context)
            self.rpc(self.director, request._name, 'action_approve', request.ids, context=context)
            self.assertFalse(self.todos(request), context)
