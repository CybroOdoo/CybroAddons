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

from ..models.access_studio_profile import without_profiles

OPERATIONS = ('read', 'create', 'write', 'unlink', 'copy', 'archive', 'import', 'export')


class AccessStudioCheck(models.TransientModel):
    """Explain what a user may do on a model or a record, and why not."""
    _name = 'access.studio.check'
    _description = 'Check the Access of a User'

    user_id = fields.Many2one('res.users', string="User", required=True)
    model_id = fields.Many2one(
        'ir.model', string="Model", required=True, ondelete='cascade',
        domain=[('transient', '=', False), ('abstract', '=', False)])
    record_id = fields.Integer(string="Record ID", help="Leave empty to check the model in general.")
    line_ids = fields.One2many('access.studio.check.line', 'check_id', string="Result")
    field_summary = fields.Text(string="Restricted Fields", readonly=True)

    def action_check(self):
        """Compute the result and show it in the same window."""
        self.ensure_one()
        model = self.env[self.model_id.model]
        record = model.sudo().with_context(active_test=False).browse(self.record_id or [])
        if self.record_id and not record.exists():
            raise UserError(self.env._("There is no %(model)s with ID %(id)s.",
                                       model=self.model_id.name, id=self.record_id))
        self.line_ids.unlink()
        self.line_ids = [
            fields.Command.create({'operation': operation, 'result': result, 'reason': reason})
            for operation, result, reason in self._explain(record)
        ]
        self.field_summary = self._explain_fields()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Check Access"),
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    def _user_env(self):
        user = self.user_id
        return self.env(user=user.id, su=False, context={'allowed_company_ids': user.company_ids.ids})

    def _explain(self, record):
        """Yield ``(operation, 'allowed' or 'refused', reason)``."""
        env = self._user_env()
        record = record.with_env(env)
        rules = env['access.studio.profile']._get_rules()
        for operation in OPERATIONS:
            standard = {'copy': 'create', 'import': 'create', 'archive': 'write', 'export': 'read'}.get(
                operation, operation)
            target = record.browse() if standard == 'create' else record
            with without_profiles():
                allowed = target.has_access(standard)
                env._access_cache.clear()
            if operation == 'export' and allowed:
                allowed = env.user.has_group('base.group_allow_export')
            if not allowed:
                yield operation, 'refused', self.env._("Standard access rights of Odoo")
                continue
            profile = rules['denied'].get(record._name, {}).get(operation) if rules else False
            if not profile and not target.has_access(standard):
                profile = target._access_studio_limit(standard)[1]
            env._access_cache.clear()
            if profile:
                yield operation, 'refused', self.env._("Access profile: %s", profile)
            else:
                yield operation, 'allowed', False

    def _explain_fields(self):
        env = self._user_env()
        rules = env['access.studio.profile']._get_rules()
        if not rules:
            return False
        labels = {'hidden': self.env._("Hidden"), 'readonly': self.env._("Read-only"),
                  'required': self.env._("Required")}
        model = self.env[self.model_id.model]
        return '\n'.join(
            f"{labels[kind]}: {model._fields[name].get_description(self.env, ['string'])['string']} ({profile})"
            for kind in labels
            for name, profile in sorted(rules[kind].get(self.model_id.model, {}).items())) or False


class AccessStudioCheckLine(models.TransientModel):
    _name = 'access.studio.check.line'
    _description = 'Access Check Result'

    check_id = fields.Many2one('access.studio.check', required=True, ondelete='cascade')
    operation = fields.Selection([
        ('read', "See"), ('create', "Create"), ('write', "Edit"), ('unlink', "Delete"),
        ('copy', "Duplicate"), ('archive', "Archive"), ('import', "Import"), ('export', "Export"),
    ], readonly=True)
    result = fields.Selection([('allowed', "Allowed"), ('refused', "Refused")], readonly=True)
    reason = fields.Char(string="Refused By", readonly=True)
