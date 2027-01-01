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
import inspect
import json
import logging
from datetime import timedelta

import psycopg2
from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, ConcurrencyError, RedirectWarning, UserError
from odoo.models import get_public_method
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import format_datetime, format_list, formatLang, json_default

_logger = logging.getLogger(__name__)

ADMIN_GROUP = 'approval_management_community.approval_management_community_group_administrator'
ACTIVITY_TYPE = 'approval_management_community.mail_activity_type_approval'
# what a person may write on a request; everything else is changed by the actions of this model only
EDITABLE_FIELDS = frozenset({'subject', 'flow_id', 'description', 'request_properties'})
PASS_DURATION = timedelta(hours=24)
# requests about a document that are not finished; the same as in the unique index
OPEN_DOMAIN = [
    ('kind', '=', 'button'),
    '|', ('state', '=', 'pending'),
    '&', ('state', '=', 'approved'), ('run_state', 'in', ('failed', 'question')),
]


class ActionAsksQuestion(Exception):
    """The held action wants an answer from a person: undo it."""


class ApprovalManagementRequest(models.Model):
    _name = 'approval.management.request'
    _description = 'Approval Request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'approval.management.mixin']
    _order = 'id desc'
    _mail_post_access = 'read'
    _client_default_fields = EDITABLE_FIELDS

    name = fields.Char(string="Number", readonly=True, copy=False)
    subject = fields.Char(required=True)
    flow_id = fields.Many2one(
        'approval.management.flow', string="Request Type", required=True, index=True, ondelete='restrict',
        domain=[('kind', '=', 'request')])
    kind = fields.Selection(related='flow_id.kind', store=True)
    requester_id = fields.Many2one(
        'res.users', required=True, index=True, readonly=True, copy=False, ondelete='restrict',
        default=lambda self: self.env.user)
    company_id = fields.Many2one(
        'res.company', readonly=True, copy=False, default=lambda self: self.env.company)
    state = fields.Selection([
        ('draft', "Draft"),
        ('pending', "Waiting for Approval"),
        ('approved', "Approved"),
        ('rejected', "Rejected"),
        ('withdrawn', "Withdrawn"),
    ], string="Status", required=True, index=True, readonly=True, copy=False, default='draft')
    submit_date = fields.Datetime(string="Submitted", readonly=True, copy=False)
    description = fields.Text()
    request_properties = fields.Properties(
        string="Details", definition='flow_id.request_properties_definition', copy=True)
    approver_ids = fields.One2many(
        'approval.management.approver', 'request_id', string="Approvers", readonly=True, copy=False)
    awaited_text = fields.Char(string="Waiting For", compute='_compute_awaited_text')
    revision = fields.Integer(readonly=True, copy=False)

    # document whose button waits
    res_model = fields.Char(string="Document Model", readonly=True, copy=False)
    res_id = fields.Many2oneReference(string="Document ID", model_field='res_model', readonly=True, copy=False)
    document_name = fields.Char(string="Document", readonly=True, copy=False)
    document_type = fields.Char(compute='_compute_document_type')
    button_key = fields.Char(readonly=True, copy=False)
    button_label = fields.Char(string="Action", readonly=True, copy=False)
    held_call = fields.Json(readonly=True, copy=False, groups='base.group_system')
    # also holds values that are compared but never shown
    key_values = fields.Json(string="Stored Key Values", readonly=True, copy=False, groups='base.group_system')
    key_values_html = fields.Html(string="Key Values", compute='_compute_key_values_html', compute_sudo=True)

    # running the button after the last approval
    run_state = fields.Selection([
        ('done', "Done"),
        ('failed', "Could not run"),
        ('question', "Asks a question"),
    ], string="Result", readonly=True, copy=False)
    run_message = fields.Char(string="Problem", readonly=True, copy=False)
    document_state = fields.Char(
        readonly=True, copy=False, help="Status of the document when its action asked a question.")
    pass_date = fields.Datetime(
        readonly=True, copy=False, help="Start of the 24 hours in which the requester can finish the action.")

    can_decide = fields.Boolean(compute='_compute_allowed_actions')
    can_decide_for_others = fields.Boolean(compute='_compute_allowed_actions')
    can_withdraw = fields.Boolean(compute='_compute_allowed_actions')
    can_run = fields.Boolean(compute='_compute_allowed_actions')
    is_requester = fields.Boolean(compute='_compute_allowed_actions')

    _open_document_uniq = models.UniqueIndex(
        "(res_model, res_id, button_key) WHERE res_model IS NOT NULL AND "
        "(state = 'pending' OR (state = 'approved' AND run_state IN ('failed', 'question')))",
        "This document is already waiting for approval.",
    )

    @api.depends('name', 'subject')
    def _compute_display_name(self):
        for request in self:
            request.display_name = ' - '.join(filter(None, [request.name, request.subject]))

    @api.depends('approver_ids.state', 'approver_ids.user_id')
    def _compute_awaited_text(self):
        for request in self:
            request.awaited_text = request._get_awaited_names()

    @api.depends('res_model')
    @api.depends_context('lang')
    def _compute_document_type(self):
        IrModel = self.env['ir.model'].sudo()  # sudo: only the name of the document type is shown
        for request in self:
            request.document_type = IrModel._get(request.res_model).name if request.res_model else False

    @api.depends('key_values', 'held_call')
    @api.depends_context('lang')
    def _compute_key_values_html(self):
        row = Markup('<tr><th class="fw-normal text-muted pe-4">%s</th><td>%s</td></tr>')
        for request in self:
            model_fields = self.env[request.res_model]._fields if request.res_model in self.env else {}
            rows = [
                (model_fields[item['name']]._description_string(self.env), item['text'] or '-')
                for item in request.key_values or [] if item['name'] in model_fields and item['text'] is not None
            ]
            held_call = request.held_call or {}
            if extra := [*held_call.get('args', []), *held_call.get('kwargs', {}).items()]:
                # another program can send more than a click: the approvers have to know
                rows.append((self.env._("Sent with the click"), json.dumps(extra, ensure_ascii=False)))
            table = Markup('<table class="o_approval_management_values">%s</table>')
            request.key_values_html = table % Markup().join(row % values for values in rows) if rows else False

    @api.depends('state', 'run_state', 'requester_id', 'approver_ids.state', 'approver_ids.user_id')
    @api.depends_context('uid')
    def _compute_allowed_actions(self):
        user = self.env.user
        is_admin = user.has_group(ADMIN_GROUP)
        for request in self:
            pending = request.approver_ids.filtered(lambda line: line.state == 'pending')
            waiting = request.state == 'pending'
            own = request.requester_id == user
            request.is_requester = own
            request.can_decide = waiting and user in pending.user_id
            request.can_decide_for_others = (
                waiting and is_admin and bool(pending.user_id - user)
                and (not own or request.sudo().flow_id.allow_own)  # sudo: only the option is read
            )
            request.can_withdraw = (own or is_admin) and request._is_unfinished()
            request.can_run = request.state == 'approved' and request.run_state == 'failed' and (own or is_admin)

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        if not self.env.su:
            self._check_editable_fields({name for vals in vals_list for name in vals})
        for vals in vals_list:
            # sudo: the sequence is not readable by everyone
            vals['name'] = self.env['ir.sequence'].sudo().next_by_code('approval.management.request')
        requests = super().create(vals_list)
        requests._check_request_type()
        return requests

    def write(self, vals):
        if not self.env.su:
            self._check_editable_fields(vals.keys())
            if any(request.state != 'draft' for request in self):
                raise UserError(self.env._("Only a draft request can be changed."))
        result = super().write(vals)
        if 'flow_id' in vals:
            self._check_request_type()
        return result

    def onchange(self, values, field_names, fields_spec):
        """Show the fields of a request type as soon as it is chosen, also when none has a default value."""
        result = super().onchange(values, field_names, fields_spec)
        if 'flow_id' in field_names and 'request_properties' in fields_spec:
            request = self.new({'flow_id': values.get('flow_id')})
            result['value'].setdefault(
                'request_properties', request.web_read({'request_properties': {}})[0]['request_properties'])
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(request.state != 'draft' for request in self):
            raise UserError(self.env._("Only a draft request can be deleted. The others are part of the history."))

    @api.model
    def _check_editable_fields(self, names):
        if set(names) - EDITABLE_FIELDS:
            raise AccessError(self.env._("The status and the approvers of a request are changed by its buttons only."))

    def _check_request_type(self):
        """A person fills in requests; the ones about a document are made by the click on its button."""
        if self.env.su:
            return
        self.flow_id.check_access('read')
        if any(request.kind != 'request' for request in self):
            raise AccessError(self.env._("Choose one of the request types."))

    # ------------------------------------------------------
    # Buttons
    # ------------------------------------------------------

    def action_submit(self):
        """The requester sends a draft to the approvers."""
        self.ensure_one()
        request = self._get_own_request()
        if request.state != 'draft':
            raise UserError(self.env._("This request was already submitted."))
        flow = request.flow_id
        if not flow.active:
            raise UserError(self.env._("The request type “%s” is no longer used.", flow.name))
        request.write({
            'submit_date': fields.Datetime.now(), 'state': 'pending',
            'company_id': (flow.company_id or request.company_id).id,
        })
        request._post(self.env._("Request submitted."))
        request._ask(flow._get_approver_vals(request, request.requester_id, request.company_id))
        return True

    def action_reset_to_draft(self):
        """The requester corrects a rejected or withdrawn request."""
        self.ensure_one()
        request = self._get_own_request()
        if request.kind != 'request' or request.state not in ('rejected', 'withdrawn'):
            raise UserError(self.env._("Only a rejected or withdrawn request can be reset to draft."))
        request.approver_ids.unlink()
        request.write({'state': 'draft', 'submit_date': False})
        request._post(self.env._("Request reset to draft."))
        return True

    def action_approve(self):
        self.ensure_one()
        return self._get_notification(self._decide('approved'))

    def action_reject(self):
        self.ensure_one()
        self.check_access('read')
        return self._get_decision_action(self.env._("Reject"), decision='rejected')

    def action_decide_for_others(self):
        self.ensure_one()
        self.check_access('read')
        return self._get_decision_action(self.env._("Decide for the Approvers"), decision='approved', for_others=True)

    def action_approve_selected(self):
        """Approve several requests; one that cannot be approved does not stop the others."""
        approved = 0
        problems = []
        for request in self:
            try:
                with self.env.cr.savepoint():
                    outcome = request._decide('approved')
            except UserError as error:
                problems.append('%s: %s' % (request.subject, error))
                continue
            approved += outcome['decided']
            if outcome['type'] != 'success':
                problems.append('%s: %s' % (request.subject, outcome['message']))
        message = self.env._("Approved: %(approved)s of %(total)s.", approved=approved, total=len(self))
        return self._get_notification({
            'type': 'warning' if problems else 'success',
            'message': '\n'.join([message, *problems]),
            'sticky': bool(problems),
        })

    def action_withdraw(self):
        """The requester or an administrator ends a request that is not finished."""
        self.ensure_one()
        self.check_access('read')
        if not self.can_withdraw:
            raise AccessError(self.env._("Only the requester can withdraw a request that is not finished."))
        request = self.sudo()  # sudo: people cannot write the status; who may withdraw was checked above
        request._lock()
        request._close('withdrawn', self.env._("Request withdrawn."))
        return True

    def action_run_again(self):
        """Run the button again after a failure, always with the rights of the requester."""
        self.ensure_one()
        self.check_access('read')
        if not self.can_run:
            raise AccessError(self.env._("Only the requester can run this action again."))
        request = self.sudo()  # sudo: people cannot write the result; who may run it was checked above
        request._lock()
        if not request._get_document():
            request._close_without_document()
        elif changes := request._get_changes():
            request._restart(changes)
        else:
            request._run_held_action()
        return self._get_notification(request._get_outcome())

    def action_open_document(self):
        self.ensure_one()
        self.check_access('read')
        if self.kind == 'request':
            return self._get_records_action()
        document = self._get_document()
        if not document:
            raise UserError(self.env._("This document no longer exists."))
        if not document.has_access('read'):
            raise UserError(self.env._(
                "You have no access to this document. You can decide with the values shown on the request."))
        return document._get_records_action(
            name=self.document_name, context={'approval_management_model': self.res_model})

    @api.model
    @api.readonly
    def get_document_status(self, res_model, res_id):
        """Return what the status panel shows on a document: every unfinished request, else the last finished one.

        :return: list of dicts, see ``_get_panel_data``
        """
        if res_model not in self.env or not isinstance(res_id, int):
            return []
        document = self.env[res_model].browse(res_id).exists()
        if not document or not document.has_access('read'):
            return []
        # sudo: everyone who can read the document may see who has to approve it
        requests = self.sudo().search([
            ('kind', '=', 'button'), ('res_model', '=', res_model), ('res_id', '=', res_id),
            ('state', 'not in', ('draft', 'withdrawn')),
        ])
        return [
            request._get_panel_data()
            for request in requests.filtered(lambda request: request._is_unfinished()) or requests[:1]
        ]

    # ------------------------------------------------------
    # Information for the screens
    # ------------------------------------------------------

    @api.model
    def _get_panel_models(self):
        """Return the models with an active flow or with a request."""
        # sudo: users cannot read button flows, and the names of the models are no secret
        flows = self.env['approval.management.flow'].sudo().search([('kind', '=', 'button')])
        used = self.sudo()._read_group([('res_model', '!=', False)], ['res_model'])
        return sorted({*flows.mapped('model_name'), *(res_model for (res_model,) in used)})

    def _get_panel_data(self):
        self.ensure_one()
        levels = []
        for _level, lines in self.approver_ids.grouped('level').items():
            states = lines.mapped('state')
            state = next(
                (state for state in ('rejected', 'pending', 'waiting', 'approved') if state in states), 'skipped')
            shown = lines.filtered(lambda line: line.state in ('approved', 'rejected', 'pending', 'waiting'))
            decided = shown.filtered(lambda line: line.state == state) or shown
            levels.append({
                'name': lines[0].level_name,
                'state': state,
                'state_label': dict(lines._fields['state']._description_selection(self.env))[state],
                'users': format_list(self.env, (decided.decided_by_id or decided.user_id).mapped('name'))
                if state in ('approved', 'rejected') else self._join_names(decided, lines[0].approval_type),
            })
        outcome = self._get_outcome()
        return {
            'id': self.id,
            'button': self.button_label,
            'state': self.state,
            'type': outcome['type'],
            # the levels name the people who are awaited
            'message': self.env._("Waiting for approval") if self.state == 'pending' else outcome['message'],
            'levels': levels,
            'can_decide': self.can_decide,
            'can_decide_for_others': self.can_decide_for_others and not self.can_decide,
            'can_withdraw': self.can_withdraw,
            'can_run': self.can_run,
        }

    def _join_names(self, lines, approval_type):
        """Name the people who are asked, in a form that says whether one of them is enough."""
        names = lines.user_id.mapped('name')
        if len(names) > 4:
            names = [*names[:3], self.env._("%s others", len(names) - 3)]
        return format_list(self.env, names, 'or' if approval_type == 'any' else 'standard')

    def _get_awaited_names(self):
        self.ensure_one()
        lines = self.approver_ids.filtered(lambda line: line.state == 'pending')
        return self._join_names(lines, lines[0].approval_type) if lines else ''

    def _is_unfinished(self):
        """Tell whether something still has to happen: a decision, another run or the answer to a question."""
        self.ensure_one()
        return self.state == 'pending' or (
            self.state == 'approved' and self.run_state in ('failed', 'question') and not self._is_question_answered())

    def _is_question_answered(self):
        """Tell whether the requester clicked again and the document moved on since."""
        self.ensure_one()
        return bool(
            self.run_state == 'question' and self.pass_date
            and self.document_state != self.sudo()._get_document_state())  # sudo: only the status is compared

    def _get_outcome(self):
        """Describe in one sentence where the request stands.

        :return: dict with the ``type`` of the message, the ``message``, and whether a decision was made
        """
        self.ensure_one()
        kind, message = 'success', self.env._("Approved.")
        if self.state == 'draft':
            kind, message = 'info', self.env._("Not submitted yet.")
        elif self.state == 'pending':
            kind, message = 'info', self.env._("Waiting for approval by %s.", self._get_awaited_names())
        elif self.state == 'rejected':
            line = self.approver_ids.filtered(lambda line: line.state == 'rejected')[:1]
            kind, message = 'danger', self.env._(
                "Rejected by %(user)s: %(reason)s", user=line.decided_by_id.name, reason=line.reason)
        elif self.state == 'withdrawn':
            kind, message = 'warning', self.env._("Withdrawn.")
        elif self.run_state == 'failed':
            kind, message = 'danger', self.env._(
                "Approved, but “%(button)s” could not run: %(problem)s", button=self.button_label,
                problem=self.run_message)
        elif self.run_state == 'done' or self._is_question_answered():
            message = self.env._("Approved. “%s” is done.", self.button_label)
        elif self.run_state == 'question' and self.pass_date:
            message = self.env._(
                "Approved and started. If “%(button)s” is not finished, %(user)s can click it until %(time)s.",
                button=self.button_label, user=self.requester_id.name,
                time=format_datetime(self.env, self.pass_date + PASS_DURATION, dt_format='short'))
        elif self.run_state == 'question':
            kind, message = 'warning', self.env._(
                "Approved. “%(button)s” asks a question: %(user)s must click it once more and answer.",
                button=self.button_label, user=self.requester_id.name)
        return {'type': kind, 'message': message, 'decided': 1}

    def _get_notification(self, outcome, next_action=None):
        """Return the web client action that shows ``outcome`` and then refreshes the screen."""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': outcome['type'],
                'title': outcome.get('title', ''),
                'message': outcome['message'],
                'sticky': outcome.get('sticky', outcome['type'] == 'danger'),
                'className': 'text-prewrap',
                'next': next_action or {'type': 'ir.actions.act_window_close'},
            },
        }

    def _get_held_notification(self, result, passed):
        """Tell the person who clicked what happened to the documents.

        :param result: what the action returned for the documents that needed no approval
        :param passed: number of these documents
        """
        if len(self) == 1 and not passed:
            outcome = {**self._get_outcome(), 'title': self.document_name}
        else:
            waiting = len(self.filtered(lambda request: request.state == 'pending'))
            outcome = {
                'type': 'info',
                'title': self.env._("Approval needed"),
                'message': self.env._(
                    "Waiting for approval: %(waiting)s. Went through: %(passed)s.", waiting=waiting,
                    passed=passed + len(self) - waiting),
            }
        next_action = result if isinstance(result, dict) and result.get('type') else None
        notification = self._get_notification(outcome, next_action)
        notification['params']['approval_management_model'] = self[0].res_model
        return notification

    def _get_decision_action(self, name, **values):
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'approval.management.decision',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_request_id': self.id, **{'default_%s' % key: value for key, value in values.items()}},
        }

    # ------------------------------------------------------
    # Clicks on a document
    # ------------------------------------------------------

    @api.model
    def _get_open_requests(self, documents, button_keys):
        """Return the unfinished requests of each document, by document id."""
        return self.search([
            ('res_model', '=', documents._name), ('res_id', 'in', documents.ids), ('button_key', 'in', button_keys),
            *OPEN_DOMAIN,
        ]).grouped('res_id')

    @api.model
    def _create_for_document(self, flows, document, held_call, watched_flows):
        """Keep a click on ``document`` until ``flows`` are completed.

        :param flows: the flows that apply, more than one when a server action calls several controlled methods
        :param watched_flows: all flows of the click; another one may apply after a change of the document
        :return: the new request, or an empty recordset when every level is skipped
        """
        # sudo: the access of the person who clicked is checked, the name and the company are needed for the request
        document_sudo = document.sudo()
        company = (
            document_sudo.company_id if 'company_id' in document._fields else self.env['res.company']
        ) or flows.company_id[:1] or self.env.company
        approver_vals = flows._get_approver_vals(document, self.env.user, company)
        if all(vals.get('state') == 'skipped' for vals in approver_vals):
            return self.browse()
        # someone who may only read the document cannot stop the work of the others
        document.check_access('write')
        vals = {
            **self._get_flow_vals(flows, document_sudo, watched_flows),
            'requester_id': self.env.uid,
            'company_id': company.id,
            'state': 'pending',
            'submit_date': fields.Datetime.now(),
            'res_model': document._name,
            'res_id': document.id,
            'held_call': self._prepare_held_call(document, held_call),
        }
        # the database must know the requests that this click closed
        self.flush_model(['state', 'run_state'])
        try:
            request = self.create(vals)
        except psycopg2.errors.UniqueViolation as error:
            # someone clicked at the same moment: the server makes the call again and finds the other request
            raise ConcurrencyError("The document is already waiting for approval") from error
        request._post(self.env._("Approval requested for “%(button)s” on %(document)s.",
                                 button=request.button_label, document=request.document_name))
        request._ask(approver_vals)
        return request

    @api.model
    def _get_flow_vals(self, flows, document, watched_flows):
        """Return the values of a request that depend on the flows that apply and on the document as it is now."""
        button_label = ' / '.join(flows.mapped('button_label'))
        key_fields = flows.key_field_ids | watched_flows.filtered('active').key_field_ids
        return {
            'subject': '%s: %s' % (button_label, document.display_name),
            'flow_id': flows[0].id,
            'button_key': flows[0].button_key,
            'button_label': button_label,
            'document_name': document.display_name,
            'key_values': self._get_key_values(document, key_fields.mapped('name')),
        }

    @api.model
    def _prepare_held_call(self, document, held_call):
        """Return the call in a form that can be stored and later made for this one document."""
        def to_json(value):
            return json.loads(json.dumps(value, default=json_default))

        if not held_call.get('action_id'):
            method = get_public_method(document, held_call['method'])
            try:
                inspect.signature(method).bind(document, *held_call['args'], **held_call['kwargs'])
            except TypeError as error:
                raise UserError(self.env._("This call does not fit the action.")) from error
        context = {}
        for key, value in held_call['context'].items():
            try:
                context[key] = to_json(value)
            except (TypeError, ValueError):
                continue
        if context.get('active_model') == document._name or held_call.get('action_id'):
            context.update(active_model=document._name, active_id=document.id, active_ids=document.ids)
        try:
            return {**to_json({**held_call, 'context': {}}), 'context': context}
        except (TypeError, ValueError) as error:
            raise UserError(self.env._("This call contains values that cannot wait for an approval.")) from error

    def _click_again(self, flows, document, held_call):
        """Answer another click on the button of an unfinished request.

        :param flows: the flows that apply to the document now, if any
        :param document: the document, as seen by the person who clicks
        :return: 'wait' when the click is held, 'pass' when it may go through, 'closed' when the request ended and
            the click has to be looked at like a new one
        """
        self.ensure_one()
        self._lock()
        if changes := self._get_changes():
            if flows[:1] != self.flow_id:
                self._close('withdrawn', self.env._(
                    "The document was changed and another approval rule applies: %s", self._describe(changes)))
                return 'closed'
            self._restart(changes)
            return 'wait'
        if self.state == 'pending':
            return 'wait'
        now = fields.Datetime.now()
        if self.run_state == 'question' and self.pass_date and self.pass_date + PASS_DURATION < now:
            self.run_state = 'done'
            return 'closed'
        if self.requester_id != self.env.user:
            if self.run_state == 'failed' and document.has_access('write'):
                self._close('withdrawn', self.env._(
                    "%(user)s clicked “%(button)s” too, so a new approval is needed.",
                    user=self.env.user.name, button=self.button_label))
                return 'closed'
            return 'wait'
        if self.run_state == 'failed':
            self._run_held_action()
            return 'wait'
        same_action = held_call.get('action_id') and held_call['action_id'] == self.held_call.get('action_id')
        if not same_action and set(flows.mapped('button_key')) - {self.button_key}:
            # this click does more than what was approved
            return 'wait'
        if not self.pass_date:
            self.pass_date = now
            self._post(self.env._("The requester clicked “%s” again to answer its question.", self.button_label))
        return 'pass'

    # ------------------------------------------------------
    # Course of a request (these methods expect a request in sudo)
    # ------------------------------------------------------

    def _get_own_request(self):
        """Check that the current user made this request and return it locked and writable."""
        self.ensure_one()
        self.check_access('read')
        if self.requester_id != self.env.user:
            raise AccessError(self.env._("Only the requester can do this."))
        request = self.sudo()  # sudo: people cannot write the status; the requester was checked above
        request._lock()
        return request

    def _lock(self):
        """Let only one person at a time work on a request.

        This write waits for another open transaction on the same request. The database then refuses it, and the
        server makes the whole call again, which sees what the other person did.
        """
        self.revision += 1
        self.flush_recordset(['revision'])

    def _ask(self, approver_vals):
        """Start with the first level of these approvers."""
        self.approver_ids.unlink()
        self.approver_ids = [Command.create(vals) for vals in approver_vals]
        self._ask_next_level()

    def _ask_next_level(self):
        """Ask the people of the next level, or finish when no level is left."""
        self._remove_todos()
        waiting = self.approver_ids.filtered(lambda line: line.state == 'waiting')
        if waiting:
            level = min(waiting.mapped('level'))
            lines = waiting.filtered(lambda line: line.level == level)
            lines.state = 'pending'
            for user in lines.user_id:
                self._with_todo_context().activity_schedule(
                    ACTIVITY_TYPE, user_id=user.id,
                    summary=self.with_context(lang=user.lang).env._("Approve: %s", self.subject))
            return
        self.state = 'approved'
        if self.kind == 'button':
            self._run_held_action()
        else:
            self._tell_requester(self.env._("Your request is approved."))

    def _decide(self, decision, reason='', for_others=False):
        """Record the decision of the current user on the current level.

        This is the only way to a decision, so everything is checked here.

        :param decision: 'approved' or 'rejected'
        :param for_others: an approval administrator decides instead of the awaited approvers
        :return: see ``_get_outcome``
        """
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        request = self.sudo()  # sudo: approvers cannot write requests; who may decide is checked below
        request._lock()
        if request.state != 'pending':
            raise UserError(self.env._("This request no longer waits for a decision."))
        lines = request.approver_ids.filtered(lambda line: line.state == 'pending')
        if for_others:
            if not user.has_group(ADMIN_GROUP):
                raise AccessError(self.env._("Only an approval administrator can decide for someone else."))
            if request.requester_id == user and not request.flow_id.allow_own:
                raise UserError(self.env._("You cannot decide on your own request."))
        else:
            lines = lines.filtered(lambda line: line.user_id == user)
            if not lines:
                raise AccessError(self.env._("This request does not wait for your decision."))
        reason = (reason or '').strip()
        if not reason and (for_others or decision == 'rejected'):
            raise UserError(self.env._("Please give a reason."))
        if request.kind == 'button':
            if not request._get_document():
                request._close_without_document()
                return {
                    'type': 'warning', 'decided': 0,
                    'message': self.env._("The document no longer exists, so the request was closed."),
                }
            # a rejection ends the request whatever changed; only an approval depends on the values
            if decision == 'approved' and (changes := request._get_changes()):
                request._restart(changes)
                return {'type': 'warning', 'decided': 0, 'message': self.env._(
                    "The document was changed after it was submitted, so the approval started again: %s",
                    request._describe(changes))}

        lines.write({
            'state': decision, 'date': fields.Datetime.now(), 'reason': reason, 'decided_by_id': user.id,
        })
        if decision == 'approved' or for_others:
            request._post_decision(lines, decision, reason, for_others)
        if decision == 'rejected':
            request._close('rejected', self.env._(
                "Rejected by %(user)s: %(reason)s", user=user.name, reason=reason))
            return {**request._get_outcome(), 'type': 'success'}
        level_lines = request.approver_ids.filtered(lambda line: line.level == lines[0].level)
        open_lines = level_lines.filtered(lambda line: line.state == 'pending')
        if open_lines and lines[0].approval_type == 'all':
            request._remove_todos(user)
        else:
            open_lines.state = 'closed'
            request._ask_next_level()
        outcome = request._get_outcome()
        return {**outcome, 'type': 'success'} if request.state == 'pending' else outcome

    def _post_decision(self, lines, decision, reason, for_others):
        values = {'level': lines[0].level_name, 'names': format_list(self.env, lines.user_id.mapped('name'))}
        if for_others:
            message = self.env._("Level “%(level)s” approved for %(names)s.", **values) if decision == 'approved' \
                else self.env._("Level “%(level)s” rejected for %(names)s.", **values)
        else:
            message = self.env._("Level “%s” approved.", values['level']) if decision == 'approved' \
                else self.env._("Level “%s” rejected.", values['level'])
        self._post(' '.join(filter(None, [message, reason])))

    def _restart(self, changes):
        """Ask again from the first level, because the approvers agreed to other values."""
        document = self._get_document()
        held_flows = self._get_held_flows()
        flows = held_flows._get_applying(
            document.with_context(allowed_company_ids=self.company_id.ids)) or self.flow_id
        self.write({
            'state': 'pending', 'run_state': False, 'run_message': False, 'pass_date': False,
            **self._get_flow_vals(flows, document, held_flows),
        })
        self._post(self.env._("The document was changed, so the approval starts again: %s", self._describe(changes)))
        self._ask(flows._get_approver_vals(document, self.requester_id, self.company_id))

    def _get_held_flows(self):
        """Return the flows that can apply to the held click."""
        Flow = self.env['approval.management.flow']
        if action_id := (self.held_call or {}).get('action_id'):
            action = self.env['ir.actions.server'].browse(action_id).exists()
            return Flow._get_action_flows(action, (self.res_model,))
        return Flow._browse_flows(Flow._get_flows_by_button().get((self.res_model, self.button_key), ()))

    def _close_without_document(self):
        for request in self:
            if request.pass_date:
                # the requester could finish the action before the document was deleted
                request.run_state = 'done'
                continue
            request = request.with_context(lang=request.requester_id.lang)
            request._close('withdrawn', request.env._("The document no longer exists, so the request was closed."))

    @api.autovacuum
    def _gc_requests_without_document(self):
        """Ask nobody about deleted documents any more."""
        for model_name, requests in self.search(OPEN_DOMAIN).grouped('res_model').items():
            if model_name in self.env:
                existing_ids = set(self.env[model_name].browse(requests.mapped('res_id')).exists().ids)
                requests = requests.filtered(lambda request: request.res_id not in existing_ids)
            requests._close_without_document()

    def _close(self, state, message):
        """End the request without running anything."""
        self.approver_ids.filtered(lambda line: line.state in ('waiting', 'pending')).state = 'closed'
        self._remove_todos()
        self.write({'state': state, 'run_state': False})
        self._tell_requester(message)

    def _remove_todos(self, user=None):
        self._with_todo_context().activity_unlink([ACTIVITY_TYPE], user_id=user.id if user else None)

    def _with_todo_context(self):
        """Forget the other context keys of the client: some of them stop, hide or keep to-dos."""
        return self.with_context({
            key: self.env.context[key] for key in ('lang', 'tz', 'allowed_company_ids') if key in self.env.context
        })

    def _post(self, message, **kwargs):
        self.message_post(body=message, **kwargs)

    def _tell_requester(self, message):
        """Write in the history and notify the requester, who is not notified of own actions."""
        self._post(message, partner_ids=self.requester_id.partner_id.ids)

    # ------------------------------------------------------
    # Document
    # ------------------------------------------------------

    def _get_document(self):
        """Return the document in the current environment; empty when it does not exist any more."""
        self.ensure_one()
        if self.res_model not in self.env:
            return self.browse()
        return self.env[self.res_model].browse(self.res_id).exists()

    def _get_document_state(self):
        """Return the status of the document, when its model has one."""
        document = self._get_document()
        return document.state if 'state' in document._fields else False

    @api.model
    def _get_key_values(self, document, names):
        """Return the values of these fields as shown to the approvers and as compared later."""
        document = document.sudo()  # sudo: the approvers see these values even without access to the document
        values = []
        for name in names:
            field = document._fields.get(name)
            if not field:
                continue
            value = document[name]
            if field.relational:
                raw, text = sorted(value.ids), ', '.join(value.mapped('display_name'))
            elif field.type in ('float', 'monetary'):
                raw, text = round(value, 6), self._format_number(document, field, value)
            elif field.type == 'boolean':
                raw, text = value, self.env._("Yes") if value else self.env._("No")
            elif field.type == 'selection':
                raw, text = value, dict(field._description_selection(document.env)).get(value, '')
            else:
                raw = json.loads(json.dumps(value, default=json_default))
                text = str(raw or '')
            # a value that only some groups may see is compared, but not shown
            values.append({'name': name, 'raw': raw, 'text': None if field.groups else text})
        return values

    @api.model
    def _format_number(self, document, field, value):
        currency_field = field.get_currency_field(document) if field.type == 'monetary' else None
        currency = document[currency_field] if currency_field else None
        if currency:
            return currency.format(value)
        return formatLang(self.env, value, digits=2)

    def _get_changes(self):
        """Compare the document with what the approvers were shown.

        :return: list of ``(field name, old text, new text)``; the texts are ``None`` when they may not be shown
        """
        self.ensure_one()
        document = self._get_document()
        if self.kind != 'button' or not document:
            return []
        old_values = {item['name']: item for item in self.key_values or []}
        return [
            (item['name'], old_values[item['name']]['text'], item['text'])
            for item in self._get_key_values(document, list(old_values))
            if item['raw'] != old_values[item['name']]['raw']
        ]

    def _describe(self, changes):
        texts = []
        for name, old, new in changes:
            field = self.env[self.res_model]._fields[name]
            label = field._description_string(self.env)
            texts.append(label if field.groups else self.env._(
                "%(field)s from %(old)s to %(new)s", field=label, old=old or '-', new=new or '-'))
        return ', '.join(texts)

    # ------------------------------------------------------
    # Running the held action
    # ------------------------------------------------------

    def _run_held_action(self):
        """Run the button with the rights of the requester and remember what came out of it.

        It runs in a savepoint: a failure undoes the action but keeps the approvals.
        """
        self.ensure_one()
        state = self._get_document_state()
        try:
            with self.env.cr.savepoint():
                result = self._call_as_requester()
                opens_window = isinstance(result, dict) and result.get('type') == 'ir.actions.act_window' \
                    and result.get('target') == 'new'
                new_state = self._get_document_state()
                if opens_window and new_state == state:
                    raise ActionAsksQuestion
        except ActionAsksQuestion:
            self.document_state = state
            self._set_result('question')
        except (*PG_CONCURRENCY_EXCEPTIONS_TO_RETRY, ConcurrencyError):
            # the server makes the whole call again, approval included
            raise
        except RedirectWarning as warning:
            self._set_result('failed', warning.args[0])
        except UserError as error:
            self._set_result('failed', str(error))
        except psycopg2.Error as error:
            self._set_result('failed', self.env[self.res_model]._sql_error_to_message(error))
        except Exception as error:
            # any mistake in the code of another module ends here: it must not undo the approvals, nor stop someone
            # who approves several requests
            _logger.warning("Approved action of request %s could not run", self.name, exc_info=True)
            self._set_result('failed', str(error.__context__ or error).strip() if self.held_call.get('action_id')
                             else self.env._("An unexpected error occurred. Please ask an administrator to check it."))
        else:
            if opens_window:
                # part of the work is done, or all of it and the window only informs: keep it and let the requester
                # finish. What the action itself changed was approved, so later changes are compared with that.
                key_values = self.key_values or []
                names = [item['name'] for item in key_values]
                raw_values = {item['name']: item['raw'] for item in self._get_key_values(self._get_document(), names)}
                self.write({
                    'document_state': new_state, 'pass_date': fields.Datetime.now(),
                    'key_values': [
                        {**item, 'raw': raw_values.get(item['name'], item['raw'])} for item in key_values],
                })
            self._set_result('question' if opens_window else 'done')

    def _call_as_requester(self):
        """Make the held call for the document, as the person who clicked."""
        requester = self.requester_id
        held_call = self.held_call
        if not requester.active:
            raise UserError(self.env._("%s, who made the request, is no longer an active user.", requester.name))
        context = dict(held_call['context'])
        companies = [
            company_id for company_id in context.pop('allowed_company_ids', None) or []
            if company_id in requester.company_ids.ids
        ]
        if companies:
            context['allowed_company_ids'] = companies
        context.setdefault('lang', requester.lang)
        env = self.env(user=requester.id, context=context, su=False)
        document = env[self.res_model].browse(self.res_id).exists()
        if not document:
            raise UserError(self.env._("This document no longer exists."))
        if action_id := held_call.get('action_id'):
            action = env['ir.actions.server'].browse(action_id).exists()
            if not action:
                raise UserError(self.env._("This action no longer exists."))
            return action.run()
        try:
            method = get_public_method(document, held_call['method'])
        except AttributeError as error:
            raise UserError(self.env._("This action no longer exists.")) from error
        return method(document, *held_call['args'], **held_call['kwargs'])

    def _set_result(self, run_state, problem=False):
        """Store the result of the run and tell the requester."""
        self.write({'run_state': run_state, 'run_message': problem})
        message = self._get_outcome()['message']
        if run_state == 'done':
            message = self.env._("Approved. “%(button)s” was run with the rights of %(user)s.",
                                 button=self.button_label, user=self.requester_id.name)
        self._tell_requester(message)
