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
import json
from datetime import timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError

# Business documents covered by the ready-made profiles, when they are installed
DOCUMENTS = (
    'res.partner', 'product.template', 'product.product', 'crm.lead', 'sale.order', 'purchase.order',
    'account.move', 'account.payment', 'stock.picking', 'project.project', 'project.task', 'hr.employee',
)


class AccessStudioNew(models.TransientModel):
    """Create a profile from a ready-made one or from a file."""
    _name = 'access.studio.new'
    _description = 'New Access Profile'

    kind = fields.Selection([
        ('auditor', "Auditor: see everything, change nothing"),
        ('no_export', "No data export: business documents cannot be exported"),
        ('no_delete', "No deletion: business documents cannot be deleted or archived"),
        ('secure_login', "Secure login: one session, logged out after 30 minutes, no developer mode"),
        ('temporary', "Temporary worker: 30 days of extra limits, no deletion or export"),
        ('file', "From a file exported by this app"),
    ], string="Start From", required=True, default='auditor')
    user_ids = fields.Many2many('res.users', string="Users")
    file = fields.Binary(attachment=False)
    filename = fields.Char()
    missing = fields.Text(string="Not Found in This Database", readonly=True)
    profile_ids = fields.Many2many(
        'access.studio.profile', readonly=True, context={'active_test': False})

    def action_create_profile(self):
        """Create the profile and open it."""
        self.ensure_one()
        if self.kind == 'file':
            return self._import_file()
        labels = {
            'auditor': self.env._("Auditor"), 'no_export': self.env._("No data export"),
            'no_delete': self.env._("No deletion"), 'secure_login': self.env._("Secure login"),
            'temporary': self.env._("Temporary worker"),
        }
        self.profile_ids = self.env['access.studio.profile'].create({
            'name': labels[self.kind], 'user_ids': [Command.set(self.user_ids.ids)],
            **getattr(self, f'_values_{self.kind}')()})
        return self.action_open()

    def _document_rules(self, **vals):
        return [
            Command.create({'model_id': self.env['ir.model']._get_id(name), **vals})
            for name in DOCUMENTS if name in self.env]

    def _values_auditor(self):
        return {'is_readonly': True}

    def _values_no_export(self):
        return {'model_rule_ids': self._document_rules(no_export=True)}

    def _values_no_delete(self):
        return {'model_rule_ids': self._document_rules(no_unlink=True, no_archive=True)}

    def _values_secure_login(self):
        return {'single_session': True, 'idle_minutes': 30, 'disable_debug': True}

    def _values_temporary(self):
        today = fields.Date.context_today(self)
        return {
            'date_start': today, 'date_end': today + timedelta(days=30), 'single_session': True,
            'disable_debug': True,
            'model_rule_ids': self._document_rules(no_unlink=True, no_archive=True, no_export=True, no_import=True)}

    def _import_file(self):
        if not self.file:
            raise UserError(self.env._("Choose a file to import."))
        try:
            data = json.loads(self.file.content.decode())
        except ValueError as error:
            raise UserError(self.env._("This file is not an export of access profiles.")) from error
        try:
            profiles, missing = self.env['access.studio.profile']._import_profiles(data)
        except (KeyError, TypeError, AttributeError) as error:
            raise UserError(self.env._("This file is damaged: %s", error)) from error
        self.write({'profile_ids': [Command.set(profiles.ids)], 'missing': '\n'.join(missing)})
        if not missing:
            return self.action_open()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("New Access Profile"), 'res_model': self._name,
            'res_id': self.id, 'views': [(False, 'form')], 'target': 'new',
        }

    def action_open(self):
        """Open the new profile, or the list when there are several."""
        action = self.env['ir.actions.act_window']._for_xml_id('user_access_studio.access_studio_profile_action')
        if len(self.profile_ids) == 1:
            action.update(views=[(False, 'form')], res_id=self.profile_ids.id)
        else:
            action['domain'] = [('id', 'in', self.profile_ids.ids)]
        return action
