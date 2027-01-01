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
import ast
import re
from collections import defaultdict
from collections.abc import Mapping

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

REQUEST_MODEL = 'approval.management.request'
TOTAL_FIELDS = ('amount_total', 'total_amount', 'amount')


class ApprovalManagementFlow(models.Model):
    _name = 'approval.management.flow'
    _description = 'Approval Flow'
    _order = 'sequence, id'
    _clear_cache_name = 'default'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True, help="Switch off to stop asking for approval. Running requests continue.")
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', help="Leave empty to use the flow in every company.")
    kind = fields.Selection(
        [('button', "A button on a document"), ('request', "A request people fill in")],
        string="What Needs Approval", required=True, default='button')
    model_id = fields.Many2one(
        'ir.model', string="Document Type", ondelete='set null',
        domain="[('transient', '=', False), ('abstract', '=', False), ('model', 'not like', 'approval.management.%')]")
    model_name = fields.Char(related='model_id.model', string="Document Model")
    button_key = fields.Char(
        string="Button", help="Clicking this button waits until everyone needed has approved.")
    button_label = fields.Char(compute='_compute_button_label', store=True)
    domain = fields.Char(
        string="Only When", default='[]',
        help="Documents that do not match this condition need no approval.")
    key_field_ids = fields.Many2many(
        'ir.model.fields', string="Restart When Changed", compute='_compute_key_field_ids', store=True, readonly=False,
        domain="[('model_id', '=', model_id), ('ttype', 'not in', ('binary', 'html', 'properties', 'json'))]",
        help="Approvers see the values of these fields, except fields reserved for some user groups. When one of them "
             "changes while the document is waiting, the approval starts again from the first level.")
    allow_own = fields.Boolean(
        string="Can Approve Own Requests",
        help="When the requester is also among the approvers, the requester may approve too.")
    level_ids = fields.One2many('approval.management.level', 'flow_id', string="Levels", copy=True)
    request_properties_definition = fields.PropertiesDefinition(string="Request Fields")
    request_ids = fields.One2many('approval.management.request', 'flow_id')
    request_count = fields.Integer(compute='_compute_request_count')
    summary = fields.Char(compute='_compute_summary')

    @api.depends('model_id', 'button_key')
    def _compute_button_label(self):
        for flow in self:
            labels = {
                button['key']: button['label'] for button in flow.model_id._get_approval_buttons()
            } if flow.model_id and flow.button_key else {}
            flow.button_label = labels.get(flow.button_key)

    @api.depends('kind', 'model_id', 'domain', 'level_ids.domain', 'level_ids.user_field_id')
    def _compute_key_field_ids(self):
        for flow in self:
            if flow.kind != 'button' or not flow.model_id:
                flow.key_field_ids = False
                continue
            names = set(flow.level_ids.user_field_id.mapped('name'))
            for text in [flow.domain, *flow.level_ids.mapped('domain')]:
                names |= flow._get_condition_fields(text)
            model_fields = self.env[flow.model_id.model]._fields if flow.model_id.model in self.env else {}
            names |= {next((name for name in TOTAL_FIELDS if name in model_fields), 'id')} - {'id'}
            chosen = flow.key_field_ids.filtered(lambda field: field.model_id == flow.model_id)
            flow.key_field_ids = chosen | self.env['ir.model.fields'].search([
                ('model_id', '=', flow.model_id.id), ('name', 'in', list(names)),
            ])

    def _compute_request_count(self):
        counts = dict(self.env[REQUEST_MODEL]._read_group(
            [('flow_id', 'in', self.ids)], ['flow_id'], ['__count']))
        for flow in self:
            flow.request_count = counts.get(flow._origin, 0)

    @api.depends(
        'name', 'kind', 'model_id', 'button_key', 'button_label', 'domain', 'level_ids.name', 'level_ids.sequence',
        'level_ids.domain', 'level_ids.approver_type', 'level_ids.approval_type', 'level_ids.user_ids',
        'level_ids.group_id', 'level_ids.user_field_id')
    def _compute_summary(self):
        for flow in self:
            flow.summary = flow._get_sentence()

    @api.constrains('kind', 'model_id', 'button_key')
    def _check_button(self):
        for flow in self.filtered(lambda flow: flow.kind == 'button'):
            if not flow.model_id or not flow.button_key:
                raise ValidationError(self.env._("Choose a document type and one of its buttons."))
            if not any(button['key'] == flow.button_key for button in flow.model_id._get_approval_buttons()):
                raise ValidationError(self.env._("This button does not exist on the document type “%s”.",
                                                 flow.model_id.name))

    @api.constrains('domain', 'level_ids', 'kind', 'model_id', 'request_properties_definition')
    def _check_conditions(self):
        for flow in self:
            if flow.kind == 'button' and not flow.model_id:
                continue
            flow_model = flow.model_id.model if flow.kind == 'button' else REQUEST_MODEL
            for text in [flow.domain, *flow.level_ids.mapped('domain')]:
                try:
                    flow._parse_condition(text).validate(self.env[flow_model])
                    flow._check_request_fields(text)
                except (KeyError, SyntaxError, TypeError, ValueError) as error:
                    raise ValidationError(self.env._(
                        "A condition of the flow “%s” is not valid. Please set it again.", flow.name)) from error

    @api.constrains('active', 'level_ids', 'kind', 'model_id')
    def _check_can_be_active(self):
        """A flow without a usable level would stop its button for ever, so it cannot be active."""
        for flow in self.filtered('active'):
            if flow.kind == 'button' and not flow.model_id:
                raise ValidationError(self.env._("Choose a document type and one of its buttons."))
            if not flow.level_ids:
                raise ValidationError(self.env._("Add at least one level to the flow “%s”.", flow.name))
            for level in flow.level_ids:
                if problem := level._get_problem():
                    raise ValidationError(problem)

    @api.onchange('model_id', 'kind')
    def _onchange_model_id(self):
        """The button and the conditions belong to the previous choice."""
        self.button_key = False
        self.domain = '[]'
        for level in self.level_ids:
            level.domain = '[]'
            level.user_field_id = False

    def write(self, vals):
        for name in {'kind', 'model_id', 'button_key'} & vals.keys():
            changed = self.filtered(lambda flow: flow._fields[name].convert_to_write(flow[name], flow) != vals[name])
            if changed._has_requests():
                raise UserError(self.env._(
                    "The flow “%s” already has requests, so what needs approval cannot change. "
                    "Archive it and create a new flow instead.", changed[0].name))
        result = super().write(vals)
        self.check_access('write')  # again: the new values may belong to a company the person does not have
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_except_with_requests(self):
        for flow in self:
            if flow._has_requests():
                raise UserError(self.env._(
                    "The flow “%s” has requests, so it is part of the history. Archive it instead.", flow.name))

    def _has_requests(self):
        # sudo: requests of other companies count too
        return bool(self.env[REQUEST_MODEL].sudo().search_count([('flow_id', 'in', self.ids)], limit=1))

    @api.model
    @api.readonly
    def get_button_options(self, model_id):
        """Return the buttons of a document type for the button picker of the flow form.

        :param int model_id: id of an ``ir.model`` record
        :return: list of ``[key, label]``
        """
        self.check_access('write')
        places = {
            'form': self.env._("form"),
            'list': self.env._("list"),
            'kanban': self.env._("cards"),
            'menu': self.env._("Action menu"),
        }
        options = []
        used_labels = set()
        for button in self.env['ir.model'].browse(model_id).exists()._get_approval_buttons() if model_id else []:
            if button['opens_window']:
                continue
            label = self.env._(
                "%(button)s (%(places)s)", button=button['label'],
                places=', '.join(places[place] for place in button['places']))
            if label in used_labels:
                # two different buttons look the same: add what tells them apart
                label = '%s - %s' % (label, button['key'].split(':')[1].replace('_', ' '))
            used_labels.add(label)
            options.append([button['key'], label])
        return sorted(options, key=lambda option: option[1].lower())

    def action_open_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Requests"),
            'res_model': REQUEST_MODEL,
            'view_mode': 'list,form',
            'domain': [('flow_id', '=', self.id)],
            'context': {'create': False},
        }

    # ------------------------------------------------------
    # Description and conditions
    # ------------------------------------------------------

    def _get_sentence(self):
        """Describe the whole flow in one plain sentence."""
        self.ensure_one()
        if self.kind == 'button' and not (self.model_id and self.button_key):
            return self.env._("Choose a document type and the button that needs approval.")
        if not self.level_ids:
            return self.env._("Add a level to say who approves.")
        separator = self.env._(", then ")
        levels = separator.join(level._get_sentence() for level in self.level_ids.sorted('sequence'))
        if self.kind == 'request':
            return self.env._(
                "When someone submits a “%(request)s” request, it waits until %(levels)s.",
                request=self.name or self.env._("new"), levels=levels)
        values = {'button': self.button_label, 'document': self.model_id.name, 'levels': levels}
        if self._parse_condition(self.domain).is_true():
            return self.env._(
                "When someone clicks “%(button)s” on a document of type “%(document)s”, the click waits until "
                "%(levels)s. Then “%(button)s” runs by itself.", **values)
        return self.env._(
            "When someone clicks “%(button)s” on a document of type “%(document)s” that matches the condition, the "
            "click waits until %(levels)s. Then “%(button)s” runs by itself.", **values)

    @api.model
    def _parse_condition(self, text):
        return Domain(ast.literal_eval(text or '[]'))

    @api.model
    def _get_condition_fields(self, text):
        """Return the names of the document's own fields used in a condition."""
        try:
            conditions = self._parse_condition(text).iter_conditions()
        except (SyntaxError, TypeError, ValueError):
            return set()
        return {condition.field_expr.split('.')[0] for condition in conditions}

    def _check_request_fields(self, text):
        """Refuse a condition on a field that people no longer fill in, because it would never match."""
        self.ensure_one()
        known = {definition['name'] for definition in self.request_properties_definition or []}
        for condition in self._parse_condition(text).iter_conditions():
            name, _separator, request_field = condition.field_expr.partition('.')
            if name == 'request_properties' and request_field not in known:
                raise ValueError("Unknown request field %s" % request_field)

    def _matches_condition(self, text, record):
        self.ensure_one()
        try:
            self._check_request_fields(text)
            # sudo: whether an approval is needed must not depend on what the person clicking may read
            return bool(record.sudo().filtered_domain(self._parse_condition(text)))
        except (KeyError, SyntaxError, TypeError, ValueError) as error:
            raise UserError(self.env._(
                "A condition of the approval flow “%s” no longer fits the document. "
                "Please ask an approval administrator to check it.", self.name)) from error

    def _applies_to(self, document):
        """Tell whether ``document`` needs the approval described by this flow."""
        self.ensure_one()
        if self.company_id:
            # sudo: only compares the company
            company = document.sudo().company_id if 'company_id' in document._fields else self.env['res.company']
            # a document without company belongs to every company the person works in at the moment
            if self.company_id not in (company or document.env.companies):
                return False
        return self._matches_condition(self.domain, document)

    def _get_applying(self, document):
        """Return the flows that apply to ``document``, at most one for each button."""
        applying = self.browse()
        for flows in self.filtered('active').grouped('button_key').values():
            applying += next((flow for flow in flows if flow._applies_to(document)), self.browse())
        return applying

    def _get_approver_vals(self, record, requester, company):
        """Decide who is asked about ``record``, flow by flow and level by level.

        :return: list of values for ``approval.management.approver``; skipped levels have one line without user
        """
        vals_list = []
        number = 0
        for flow in self:
            if not flow.level_ids:
                raise UserError(self.env._(
                    "The approval flow “%s” has no level. Please ask an approval administrator to add one.", flow.name))
            for level in flow.level_ids:
                number += 1
                level_vals = {'level': number, 'level_name': level.name, 'approval_type': level.approval_type}
                if level._has_condition() and not flow._matches_condition(level.domain, record):
                    vals_list.append({**level_vals, 'state': 'skipped'})
                    continue
                # sudo: see _matches_condition
                users = level._get_users(record.sudo()).filtered(lambda user: (
                    user.active and not user.share
                    and (not company or company in user.company_ids)
                    and (flow.allow_own or user != requester)
                ))
                if not users:
                    raise UserError(self.env._(
                        "Nobody can approve the level “%(level)s” of “%(flow)s” for you. "
                        "Please ask an approval administrator to add an approver.", level=level.name, flow=flow.name))
                vals_list += [{**level_vals, 'user_id': user.id} for user in users]
        return vals_list

    # ------------------------------------------------------
    # Holding calls
    # ------------------------------------------------------

    @api.model
    @api.ormcache()
    def _get_flows_by_button(self):
        """Map ``(model name, button key)`` to the ids of its flows, in the order in which they apply.

        Archived flows are included, because their running requests continue.
        """
        result = defaultdict(list)
        # sudo: users cannot read button flows
        for flow in self.sudo().with_context(active_test=False).search([('kind', '=', 'button')]):
            result[flow.model_name, flow.button_key].append(flow.id)
        return {button: tuple(ids) for button, ids in result.items()}

    @api.model
    def _call_or_hold(self, model_name, method_name, ids, context, call, args=(), kwargs=None):
        """Let a call made by a person go through, or keep it until it is approved.

        Every adapter (web client, JSON-2, XML-RPC and JSON-RPC) comes here with the call it received. Calls
        between methods on the server never do, so automatic processing is not affected. A held call returns
        normally, because an error would also undo the new approval request.

        :param ids: record ids as sent by the client
        :param context: context as sent by the client; it is never used to decide anything but the language and
            the companies, and it is checked like for any other call
        :param call: function ``(ids, context)`` that makes the original call
        :param args: other positional arguments of the call
        :param kwargs: named arguments of the call, without the context
        """
        by_button = self._get_flows_by_button()
        is_action = model_name == 'ir.actions.server' and method_name == 'run'
        if not by_button or not (is_action or (model_name, 'method:%s' % method_name) in by_button):
            return call(ids, context)
        if self.env.su or not self.env.user._is_internal():
            return call(ids, context)

        ids = self._clean_ids(ids)
        context = dict(context) if isinstance(context, Mapping) else {}
        held_call = {
            'method': method_name, 'args': list(args), 'kwargs': dict(kwargs or {}), 'context': context,
        }
        if not is_action:
            flows = self._browse_flows(by_button.get((model_name, 'method:%s' % method_name), ()))
            documents = self._get_called_documents(model_name, ids, context)
            return self._hold_documents(flows, documents, held_call, lambda document_ids: call(document_ids, context))

        result = False
        for action_id in ids:
            # sudo: users may run server actions but not read them
            action = self.env['ir.actions.server'].sudo().browse(action_id).exists()
            document_model = context.get('active_model') or action.model_name
            flows = self._get_action_flows(action, (document_model, action.model_name))
            if not flows:
                result = call([action_id], context)
                continue
            if any(flow.model_name != document_model for flow in flows):
                # its code may still find the documents that need the approval
                raise UserError(self.env._(
                    "“%(action)s” needs an approval, so it can only be started from a document of type “%(document)s”.",
                    action=action.name, document=flows[0].model_id.name))
            document_ids = self._clean_ids(context.get('active_ids')) + self._clean_ids(context.get('active_id'))
            documents = self._get_called_documents(document_model, list(dict.fromkeys(document_ids)), context)
            action.with_env(documents.env)._can_execute_action_on_records(documents)

            def call_action(new_ids, action_id=action_id):
                if not new_ids:
                    return call([action_id], context)
                return call([action_id], {**context, 'active_ids': new_ids, 'active_id': new_ids[0]})

            result = self._hold_documents(flows, documents, {**held_call, 'action_id': action_id}, call_action)
        return result

    @api.model
    def _clean_ids(self, ids):
        """Return ids sent by a client as integers, each one once.

        The database accepts '12' for 12, a comparison does not.
        """
        if not ids:
            return []
        try:
            return list(dict.fromkeys(int(item) for item in (ids if isinstance(ids, (list, tuple)) else [ids])))
        except (TypeError, ValueError) as error:
            raise UserError(self.env._("The documents of this call are not valid.")) from error

    @api.model
    def _browse_flows(self, flow_ids):
        # sudo: users cannot read button flows; order as in the list of flows
        return self.sudo().browse(flow_ids).sorted(lambda flow: (flow.sequence, flow.id))

    @api.model
    def _get_action_flows(self, action, model_names):
        """Return the flows of a server action on these models, and those of the methods its code calls."""
        actions = action
        while children := actions.child_ids - actions:
            actions |= children
        words = set(re.findall(r'\.(\w+)\s*\(', '\n'.join(
            code or '' for code in actions.filtered(lambda act: act.state == 'code').mapped('code'))))
        flow_ids = []
        for (model_name, button_key), button_flow_ids in self._get_flows_by_button().items():
            kind, name = button_key.split(':')
            if model_name in model_names and (
                name in words if kind == 'method' else int(name) in actions.ids
            ):
                flow_ids += button_flow_ids
        return self._browse_flows(flow_ids)

    @api.model
    def _get_called_documents(self, model_name, ids, context):
        """Return the documents of a call, as seen by the person who made it."""
        user_context = {
            key: context[key] for key in ('lang', 'tz', 'allowed_company_ids') if context.get(key)
        }
        user_context.setdefault('lang', self.env.user.lang)
        return self.env[model_name].with_context(user_context).browse(ids)

    @api.model
    def _hold_documents(self, flows, documents, held_call, call):
        """Hold the documents that need an approval and make the call for the others.

        :param call: function ``(ids)`` that makes the original call for these documents
        """
        existing = documents.exists()
        # the answer shows the name of the document: it is only for people who can read it
        existing.check_access('read')
        # sudo: a request is written by the module, never by the person who clicks
        Request = documents.env[REQUEST_MODEL].sudo()
        requests = Request
        open_requests = Request._get_open_requests(existing, flows.mapped('button_key'))
        for document in existing:
            applying = flows._get_applying(document)
            answers = [
                (request, request._click_again(applying, document, held_call))
                for request in open_requests.get(document.id, Request)
            ]
            waiting = Request.union(request for request, answer in answers if answer == 'wait')
            if waiting:
                requests |= waiting
            elif applying and not any(answer == 'pass' for _request, answer in answers):
                requests |= Request._create_for_document(
                    applying.with_env(Request.env), document, held_call, flows.with_env(Request.env))
        if not requests:
            return call(documents.ids)
        held_ids = set(requests.mapped('res_id'))
        passed_ids = [document_id for document_id in documents.ids if document_id not in held_ids]
        result = call(passed_ids) if passed_ids else None
        return requests._get_held_notification(result, len(passed_ids))
