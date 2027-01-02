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
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

FORMAT = 'user_access_studio'
FORMAT_VERSION = 1

SIMPLE_FIELDS = (
    'name', 'is_readonly', 'hide_chatter', 'block_login', 'allowed_ips', 'single_session', 'idle_minutes',
    'disable_debug')
LINKS = {
    'group_ids': 'res.groups',
    'hidden_menu_ids': 'ir.ui.menu',
    'hidden_report_ids': 'ir.actions.report',
    'hidden_action_ids': 'ir.actions.server',
}
RULES = {
    'model_rule_ids': (
        'no_read', 'is_readonly', 'no_create', 'no_write', 'no_unlink', 'no_copy', 'no_archive', 'no_import',
        'no_export'),
    'record_rule_ids': ('domain', 'for_read', 'for_write', 'for_create', 'for_unlink'),
    'field_rule_ids': ('access',),
}


class AccessStudioProfile(models.Model):
    """Move profiles between databases."""
    _inherit = 'access.studio.profile'

    def action_export(self):
        """Download the selected profiles as a file."""
        self.check_access('read')
        return {
            'type': 'ir.actions.act_url', 'target': 'download',
            'url': '/user_access_studio/export?ids=%s' % ','.join(map(str, self.ids)),
        }

    def _export_profiles(self):
        """Return the profiles as plain data, without the users and companies."""
        return {
            'format': FORMAT, 'version': FORMAT_VERSION,
            'profiles': [profile._export_profile() for profile in self],
        }

    def _export_profile(self):
        self.ensure_one()
        data = {name: self[name] for name in SIMPLE_FIELDS}
        for name in ('date_start', 'date_end'):
            data[name] = fields.Date.to_string(self[name])
        for name in LINKS:
            xmlids = self[name].get_external_id()
            data[name] = [{'xmlid': xmlids[record.id], 'name': record.display_name} for record in self[name]]
        for name, values in RULES.items():
            data[name] = []
            for rule in self[name]:
                line = {'model': rule.model_name, **{value: rule[value] for value in values}}
                if name == 'field_rule_ids':
                    line['field'] = rule.field_id.name
                data[name].append(line)
        data['view_rule_ids'] = [{
            'model': rule.model_name,
            'items': [{'kind': item.kind, 'name': item.name, 'label': item.label} for item in rule.item_ids],
        } for rule in self.view_rule_ids.with_context(lang='en_US')]
        return data

    @api.model
    def _import_profiles(self, data):
        """Create archived profiles from exported data.

        :return: the profiles, and what could not be found in this database
        """
        if not isinstance(data, dict) or data.get('format') != FORMAT:
            raise UserError(self.env._("This file is not an export of access profiles."))
        if data.get('version', 0) > FORMAT_VERSION:
            raise UserError(self.env._("This file comes from a newer version of the app. Update the app first."))
        profiles, missing = self, []
        for values in data['profiles']:
            vals, lost = self._import_values(values)
            profile = self.create(vals)
            if lost:
                profile.message_post(body=self.env._("Not found in this database: %s", ', '.join(lost)))
            missing += [f"{profile.name}: {name}" for name in lost]
            profiles += profile
        return profiles, missing

    @api.model
    def _import_values(self, values):
        lost = []
        vals = {name: values[name] for name in (*SIMPLE_FIELDS, 'date_start', 'date_end') if name in values}
        vals['active'] = False
        for name, model_name in LINKS.items():
            ids = []
            for link in values.get(name, []):
                record = link['xmlid'] and self.env.ref(link['xmlid'], raise_if_not_found=False)
                if record and record._name == model_name:
                    ids.append(record.id)
                else:
                    lost.append(link['name'])
            vals[name] = [Command.set(ids)]
        for name, names in RULES.items():
            vals[name] = []
            for line in values.get(name, []):
                model = self.env['ir.model']._get(line['model']) if line['model'] in self.env else None
                if not model:
                    lost.append(line['model'])
                    continue
                rule = {'model_id': model.id, **{key: line[key] for key in names if key in line}}
                if name == 'field_rule_ids':
                    if line['field'] not in self.env[line['model']]._fields:
                        lost.append(f"{line['model']}.{line['field']}")
                        continue
                    rule['field_id'] = self.env['ir.model.fields']._get(line['model'], line['field']).id
                vals[name].append(Command.create(rule))
        vals['view_rule_ids'] = []
        for line in values.get('view_rule_ids', []):
            if line['model'] not in self.env:
                lost.append(line['model'])
                continue
            model = self.env['ir.model']._get(line['model'])
            known = {
                (item.kind, item.name or item.label): item.id
                for item in self.env['access.studio.view.item']._scan(model).with_context(lang='en_US')}
            ids = []
            for item in line['items']:
                if found := known.get((item['kind'], item['name'] or item['label'])):
                    ids.append(found)
                else:
                    lost.append(item['label'])
            vals['view_rule_ids'].append(Command.create({'model_id': model.id, 'item_ids': [Command.set(ids)]}))
        return vals, lost
