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

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import BinaryBytes

from .common import AccessStudioCase


@tagged('post_install', '-at_install')
class TestExchange(AccessStudioCase):

    def test_round_trip(self):
        partner_model = self.env['ir.model']._get('res.partner')
        items = self.env['access.studio.view.item']._scan(partner_model)[:2]
        self.assertTrue(items)
        profile = self.profile(
            name='Everything', is_readonly=True, hide_chatter=True, single_session=True, idle_minutes=15,
            allowed_ips='10.0.0.0/8', date_start='2027-01-01', date_end='2027-12-31',
            group_ids=[Command.set(self.env.ref('base.group_user').ids)],
            hidden_menu_ids=[Command.set(self.env.ref('base.menu_management').ids)],
            hidden_report_ids=[Command.set(self.env['ir.actions.report'].search([], limit=1).ids)],
            model_rule_ids=self.model_rule(no_unlink=True, no_export=True),
            record_rule_ids=self.record_rule("[('function', '=', 'Seller')]", for_read=False),
            field_rule_ids=self.field_rule('ref', 'readonly'),
            view_rule_ids=[Command.create({'model_id': partner_model.id, 'item_ids': [Command.set(items.ids)]})])
        data = json.loads(json.dumps(profile._export_profiles()))
        self.assertNotIn(self.user.login, json.dumps(data), "users are not exported")
        copy, missing = self.env['access.studio.profile']._import_profiles(data)
        self.assertFalse(missing)
        self.assertFalse(copy.active or copy.user_ids)
        self.assertEqual(copy._export_profiles(), profile._export_profiles())
        copy.write({'active': True, 'user_ids': [Command.set(self.other_user.ids)]})
        self.assertFalse(self.partner.with_user(self.other_user).has_access('write'))

    def test_missing_parts(self):
        data = self.profile(model_rule_ids=self.model_rule(no_unlink=True))._export_profiles()
        profile = data['profiles'][0]
        profile['model_rule_ids'].append({'model': 'not.installed', 'no_read': True})
        profile['field_rule_ids'] = [{'model': 'res.partner', 'field': 'x_unknown', 'access': 'hidden'}]
        profile['hidden_menu_ids'] = [{'xmlid': 'nowhere.menu', 'name': 'Lost menu'}]
        created, missing = self.env['access.studio.profile']._import_profiles(data)
        self.assertEqual(len(created.model_rule_ids), 1)
        self.assertEqual([line.split(': ')[1] for line in missing],
                         ['Lost menu', 'not.installed', 'res.partner.x_unknown'])

    def test_wizard(self):
        New = self.env['access.studio.new']
        data = json.dumps(self.profile(name='Exported')._export_profiles()).encode()
        wizard = New.create({'kind': 'file', 'file': BinaryBytes(data)})
        action = wizard.action_create_profile()
        self.assertEqual(self.env['access.studio.profile'].browse(action['res_id']).name, 'Exported')
        for content in (b'not json', b'[]', b'{"format": "other"}', b'{"format": "user_access_studio"}'):
            with self.assertRaises(UserError):
                New.create({'kind': 'file', 'file': BinaryBytes(content)}).action_create_profile()

    def test_ready_made(self):
        kinds = [kind for kind, _label in self.env['access.studio.new']._fields['kind'].selection if kind != 'file']
        profiles = {}
        for kind in kinds:
            wizard = self.env['access.studio.new'].create({'kind': kind})
            profiles[kind] = self.env['access.studio.profile'].browse(wizard.action_create_profile()['res_id'])
            self.assertTrue(profiles[kind].active)
        profiles['no_delete'].user_ids = self.user
        self.assertFalse(self.target.has_access('unlink'))
        self.assertTrue(self.target.has_access('write'))
        profiles['auditor'].user_ids = self.user
        self.assertFalse(self.target.has_access('write'))
        self.assertGreater(profiles['temporary'].date_end, fields.Date.today())
