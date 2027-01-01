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
"""Shared base class and data helpers of the module's tests.

Only models of base and mail are used: partners are the documents, a primary partner form with buttons and server
actions bound to partners are what gets approved. Calls go through ``odoo.service.model.call_kw``, the function the
object service (XML-RPC, JSON-RPC) uses; the HTTP entry points have their own tests.
"""
from odoo import Command
from odoo.service import model as service_model
from odoo.tests.common import TransactionCase, new_test_user

GROUP = 'approval_management_community.approval_management_community_group_administrator'
ARCHIVE = 'method:action_archive'
PASSWORD = 'Approval-Test-1'


class ApprovalData:
    """Data helpers, shared by the transaction tests and the HTTP tests."""

    @classmethod
    def _setup_approval_data(cls):
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))

        def user(login, groups='base.group_user,base.group_partner_manager'):
            return new_test_user(cls.env, login=login, groups=groups, name=login.title(), password=PASSWORD,
                                 email='%s@example.com' % login)

        cls.admin = user('amc_admin', 'base.group_user,base.group_partner_manager,%s' % GROUP)
        cls.requester = user('amc_requester')
        cls.approver = user('amc_approver')
        cls.approver2 = user('amc_approver2')
        cls.director = user('amc_director')
        cls.outsider = user('amc_outsider')
        cls.portal = user('amc_portal', 'base.group_portal')
        cls.partner_model = cls.env['ir.model']._get('res.partner')
        cls.view = cls.env['ir.ui.view'].create({
            'name': 'amc test partner buttons', 'model': 'res.partner', 'type': 'form', 'priority': 99,
            'arch': """<form><header>
                <button name="action_archive" type="object" string="Archive It"/>
                <button name="action_unarchive" type="object" string="Restore It"/>
                <button name="open_commercial_entity" type="object" string="Open Company"/>
                </header><field name="name"/></form>""",
        })
        cls.stamp = cls._server_action('Stamp', "records.write({'comment': 'stamped'})")
        cls.STAMP = 'action:%d' % cls.stamp.id

    @classmethod
    def _server_action(cls, name, code, model='res.partner', bind=True):
        model_record = cls.env['ir.model']._get(model)
        return cls.env['ir.actions.server'].create({
            'name': name, 'model_id': model_record.id, 'state': 'code', 'code': code,
            'binding_model_id': model_record.id if bind else False,
        })

    def level(self, users=None, name='Level', **vals):
        if 'approver_type' not in vals:
            vals['user_ids'] = [Command.set((users if users is not None else self.approver).ids)]
        return Command.create({'name': name, **vals})

    def make_flow(self, key=None, levels=None, model='res.partner', **vals):
        """Create a button flow as the approval administrator."""
        flow = self.env['approval.management.flow'].with_user(self.admin).create({
            'name': 'Flow', 'kind': 'button', 'model_id': self.env['ir.model']._get(model).id,
            'button_key': key or self.STAMP,
            'level_ids': levels if levels is not None else [self.level()],
            **vals,
        }).sudo()
        # a later request of a real client reads the levels in their order, not in the order of creation
        self.env.flush_all()
        self.env.invalidate_all()
        return flow

    def make_request_flow(self, levels=None, **vals):
        return self.env['approval.management.flow'].with_user(self.admin).create({
            'name': 'Travel', 'kind': 'request', 'level_ids': levels if levels is not None else [self.level()], **vals,
        }).sudo()

    def partner(self, name='Document', **vals):
        return self.env['res.partner'].create({'name': name, **vals})

    def call(self, user, records, method='action_archive', args=(), context=None):
        """Make a call as a person does through the object service."""
        model = self.env[records._name].with_user(user)
        return service_model.call_kw(model, method, [records.ids, *args], {'context': context or {}})

    def run_action(self, user, action, records, context=None):
        context = {'active_model': records._name, 'active_ids': records.ids,
                   'active_id': records.ids[:1] and records.ids[0], **(context or {})}
        model = self.env['ir.actions.server'].with_user(user)
        return service_model.call_kw(model, 'run', [[action.id]], {'context': context})

    def click(self, user, records, context=None):
        """Click the default test button (the Stamp action)."""
        return self.run_action(user, self.stamp, records, context)

    def requests_of(self, record):
        return self.env['approval.management.request'].sudo().search(
            [('res_model', '=', record._name), ('res_id', 'in', record.ids)], order='id')

    def approve(self, request, user):
        return request.with_user(user).action_approve()

    def decide(self, request, user, decision='rejected', reason='No budget', for_others=False):
        return self.env['approval.management.decision'].with_user(user).create({
            'request_id': request.id, 'decision': decision, 'reason': reason, 'for_others': for_others,
        }).action_confirm()

    def lines(self, request):
        return request.sudo().approver_ids.sorted(lambda line: (line.level, line.id))

    def todos(self, request):
        return self.env['mail.activity'].sudo().search(
            [('res_model', '=', 'approval.management.request'), ('res_id', '=', request.id)])

    def history(self, request):
        return ' | '.join(str(body) for body in request.sudo().message_ids.mapped('body'))


class ApprovalCommon(ApprovalData, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_approval_data()
