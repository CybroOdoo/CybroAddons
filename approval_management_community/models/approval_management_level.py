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
from odoo import api, fields, models
from odoo.exceptions import UserError

from .approval_management_flow import REQUEST_MODEL


class ApprovalManagementLevel(models.Model):
    _name = 'approval.management.level'
    _description = 'Approval Level'
    _order = 'sequence, id'

    flow_id = fields.Many2one('approval.management.flow', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Level", required=True, translate=True)
    approver_type = fields.Selection(
        [('user', "Chosen users"), ('group', "A user group"), ('field', "A user on the document")],
        string="Who Approves", required=True, default='user')
    user_ids = fields.Many2many('res.users', string="Users", domain=[('share', '=', False)])
    group_id = fields.Many2one('res.groups', string="Group", ondelete='restrict')
    user_field_id = fields.Many2one(
        'ir.model.fields', string="User Field", ondelete='set null',
        domain="[('model_id', '=', model_id), ('ttype', '=', 'many2one'), ('relation', '=', 'res.users')]",
        help="The user in this field of the document approves, for example the salesperson of an order. "
             "The button cannot be used while the field is empty.")
    approval_type = fields.Selection(
        [('any', "Any one of them"), ('all', "Everyone")], string="How Many", required=True, default='any')
    domain = fields.Char(
        string="Only When", default='[]',
        help="The level is skipped when the document does not match this condition.")
    approvers_text = fields.Char(string="Approvers", compute='_compute_approvers_text')
    condition_text = fields.Char(string="Condition", compute='_compute_condition_text')
    # used by the view
    kind = fields.Selection(related='flow_id.kind')
    model_id = fields.Many2one(related='flow_id.model_id')
    condition_model = fields.Char(compute='_compute_condition_model')

    @api.depends('approver_type', 'user_ids', 'group_id.full_name', 'user_field_id')
    def _compute_approvers_text(self):
        for level in self:
            if level.approver_type == 'user':
                level.approvers_text = ', '.join(level.user_ids.mapped('name'))
            elif level.approver_type == 'group':
                level.approvers_text = level.group_id.full_name
            else:
                level.approvers_text = level.user_field_id.field_description

    @api.depends('domain')
    def _compute_condition_text(self):
        for level in self:
            level.condition_text = (
                self.env._("When the condition matches") if level._has_condition() else self.env._("Always"))

    @api.depends('flow_id.kind', 'flow_id.model_id')
    def _compute_condition_model(self):
        for level in self:
            level.condition_model = REQUEST_MODEL if level.flow_id.kind == 'request' else level.flow_id.model_id.model

    @api.constrains('approver_type', 'user_ids', 'group_id', 'user_field_id', 'domain')
    def _check_approvers(self):
        self.flow_id._check_can_be_active()
        self.flow_id._check_conditions()

    @api.onchange('approver_type')
    def _onchange_approver_type(self):
        """Forget the choices that no longer apply, so that no hidden value stays behind."""
        if self.approver_type != 'user':
            self.user_ids = False
        if self.approver_type != 'group':
            self.group_id = False
        if self.approver_type != 'field':
            self.user_field_id = False

    def write(self, vals):
        result = super().write(vals)
        self.check_access('write')  # again: the new values may belong to a company the person does not have
        return result

    def _has_condition(self):
        self.ensure_one()
        return bool(self.domain) and self.domain.strip() != '[]'

    def _get_users(self, record):
        """Return the users of the level for ``record``."""
        self.ensure_one()
        if self.approver_type == 'user':
            return self.user_ids
        if self.approver_type == 'group':
            return self.group_id.all_user_ids
        if not self.user_field_id:
            raise UserError(self.env._(
                "The user field of the level “%(level)s” of “%(flow)s” no longer exists. "
                "Please ask an approval administrator to choose another one.",
                level=self.name, flow=self.flow_id.name))
        if not record[self.user_field_id.name]:
            raise UserError(self.env._(
                "Fill in “%(field)s” on “%(document)s” first: this person has to approve.",
                field=self.user_field_id.field_description, document=record.display_name))
        return record[self.user_field_id.name]

    def _get_problem(self):
        """Return why nobody could ever approve this level, or an empty string."""
        self.ensure_one()
        if self.approver_type == 'field':
            if self.flow_id.kind == 'request':
                return self.env._(
                    "The level “%s” needs users or a group: a request has no document to take a user from.", self.name)
            if self.user_field_id.model_id != self.flow_id.model_id or self.user_field_id.relation != 'res.users':
                return self.env._("Choose the user field of the level “%s”.", self.name)
        elif not self._get_users(None).filtered(lambda user: user.active and not user.share):
            return self.env._("Nobody can approve the level “%s”. Choose at least one active user.", self.name)
        return ''

    def _get_sentence(self):
        """Describe the level in a few words, as a part of the sentence that describes the flow."""
        self.ensure_one()
        who = self.approvers_text or self.env._("(nobody yet)")
        if self.approver_type == 'field':
            sentence = self.env._("the user in “%s” approves", who)
        elif self.approver_type == 'user' and len(self.user_ids) < 2:
            sentence = self.env._("%s approves", who)
        elif self.approver_type == 'user' and self.approval_type == 'all':
            sentence = self.env._("all of %s approve", who)
        elif self.approver_type == 'user':
            sentence = self.env._("one of %s approves", who)
        elif self.approval_type == 'all':
            sentence = self.env._("everyone in the group “%s” approves", who)
        else:
            sentence = self.env._("someone in the group “%s” approves", who)
        return self.env._("%s (only when its condition matches)", sentence) if self._has_condition() else sentence
