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
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import AccessStudioCase


@tagged('post_install', '-at_install')
class TestFieldRules(AccessStudioCase):

    def test_hidden_field_never_leaves(self):
        self.profile(field_rule_ids=self.field_rule('ref'))
        self.assertNotIn('ref', self.Partner.fields_get())
        self.assertFalse(self.target.read(['ref'])[0]['ref'])
        self.assertNotIn('ref', self.target.read()[0])
        self.assertFalse(self.target.web_read({'ref': {}})[0]['ref'])
        self.assertFalse(self.Partner.search_read([('id', '=', self.partner.id)], ['ref'])[0]['ref'])
        self.assertEqual(self.partner.ref, 'SECRET')
        child = self.env['res.partner'].create({'name': 'Child', 'parent_id': self.partner.id})
        nested = child.with_user(self.user).web_read({'parent_id': {'fields': {'ref': {}}}})
        self.assertFalse(nested[0]['parent_id']['ref'])
        for name, attempt in {
            'search': lambda: self.Partner.search([('ref', '=', 'SECRET')]),
            'negated': lambda: self.Partner.search(['!', ('ref', '=like', 'S%')]),
            'count': lambda: self.Partner.search_count([('ref', '=', 'SECRET')]),
            'path': lambda: self.Partner.search([('parent_id.ref', '=', 'SECRET')]),
            'any': lambda: self.Partner.search([('parent_id', 'any', [('ref', '=', 'SECRET')])]),
            'group': lambda: self.Partner.formatted_read_group([], ['ref'], ['__count']),
            'aggregate': lambda: self.Partner.formatted_read_group([], [], ['ref:array_agg']),
            'group domain': lambda: self.Partner.formatted_read_group([('ref', '=', 'SECRET')], [], ['__count']),
            'having': lambda: self.Partner.formatted_read_group(
                [], ['function'], ['__count'], having=[('ref:count', '>', 0)]),
            'export': lambda: self.target.export_data(['name', 'ref']),
            'export path': lambda: child.with_user(self.user).export_data(['parent_id/ref']),
            'name_search': lambda: self.Partner.name_search('', [('ref', '=', 'SECRET')]),
            'write': lambda: self.target.write({'ref': 'X'}),
            'create': lambda: self.Partner.create({'name': 'New', 'ref': 'X'}),
        }.items():
            with self.subTest(name), self.assertRaises(AccessError):
                attempt()

    def test_hidden_field_in_onchange_and_copy_data(self):
        spec = {'name': {}, 'ref': {}, 'child_ids': {'fields': {'ref': {}}}, 'parent_id': {'fields': {'ref': {}}}}
        child = self.env['res.partner'].create({'name': 'Child', 'parent_id': self.partner.id, 'ref': 'SECRET2'})
        self.profile(field_rule_ids=self.field_rule('ref'))
        for record in (self.target, child.with_user(self.user), self.Partner):
            with self.subTest(record=record):
                values = {'parent_id': self.partner.id, 'name': 'Changed'}
                result = record.onchange(values, ['name', 'parent_id'], spec)
                self.assertNotIn('SECRET', str(result))
                self.assertNotIn('SECRET', str(record.onchange({}, [], spec)))
        self.assertNotIn('ref', self.target.copy_data()[0])
        with self.assertRaises(AccessError):
            self.target.copy({'ref': 'X'})
        with self.assertRaises(AccessError):
            self.target.copy({'child_ids': [Command.create({'name': 'Line', 'ref': 'X'})]})

    def test_hidden_field_in_other_public_methods(self):
        self.profile(field_rule_ids=self.field_rule('function'))
        for name, attempt in {
            'progress bar': lambda: self.Partner.read_progress_bar(
                [], 'create_date:month', {'field': 'function', 'colors': {'Buyer': 'danger'}}),
            'old read_group': lambda: self.Partner.read_group([], ['function'], ['function']),
            'web_read_group': lambda: self.Partner.web_read_group([], ['function'], ['__count']),
            'translations': lambda: self.target.get_field_translations('function'),
            'search panel': lambda: self.Partner.search_panel_select_range(
                'parent_id', search_domain=[('function', '=', 'Buyer')], enable_counters=True),
        }.items():
            with self.subTest(name):
                try:
                    result = attempt()
                except AccessError:
                    continue
                self.assertNotIn('Buyer', str(result))

    def test_hidden_field_by_filtering_methods(self):
        """Public recordset helpers must not reveal the value either."""
        self.profile(field_rule_ids=self.field_rule('ref'))
        result = self.Partner.web_search_read(
            [('id', 'in', (self.partner | self.user.partner_id).ids)], {'name': {}}, order='ref desc, name')
        self.assertEqual(result['length'], 2)

    def test_other_features_still_work(self):
        """Server code may use a hidden field on behalf of the user."""
        self.profile(field_rule_ids=self.field_rule('ref') + self.field_rule('email'))
        self.assertEqual(self.target.ref, 'SECRET')
        self.assertTrue(self.target.display_name)
        self.assertIn(self.partner.id, [row[0] for row in self.Partner.name_search('Target')])
        self.target.write({'name': 'Changed'})
        self.assertEqual(self.target.copy().ref, 'SECRET')
        self.Partner.create({'name': 'New'})

    def test_hidden_field_on_mirrors(self):
        """Hiding a contact field also hides it on users, who inherit it."""
        self.profile(field_rule_ids=self.field_rule('email'))
        Users = self.env['res.users'].with_user(self.user)
        self.assertNotIn('email', Users.fields_get())
        self.assertFalse(self.other_user.with_user(self.user).read(['email'])[0]['email'])

    def test_hidden_image(self):
        self.partner.image_1920 = self.user.image_1920 or self.env.ref('base.partner_admin').image_1920
        self.profile(field_rule_ids=self.field_rule('image_1920'))
        with self.assertRaises(AccessError):
            self.env['ir.binary'].with_user(self.user)._get_stream_from(self.target, 'image_1920')

    def test_readonly_field(self):
        self.profile(field_rule_ids=self.field_rule('ref', 'readonly'))
        self.assertEqual(self.target.read(['ref'])[0]['ref'], 'SECRET')
        self.assertTrue(self.Partner.fields_get(['ref'])['ref']['readonly'])
        for attempt in (
            lambda: self.target.write({'ref': 'X'}),
            lambda: self.Partner.create({'name': 'New', 'ref': 'X'}),
            lambda: self.Partner.with_context(default_ref='X').create({'name': 'New'}),
            lambda: self.partner.copy().with_user(self.user).web_save({'ref': 'X'}, {}),
        ):
            with self.assertRaises(AccessError):
                attempt()
        result = self.Partner.load(['name', 'ref'], [['Imported', 'X']])
        self.assertFalse(result['ids'])
        self.target.write({'name': 'Changed'})

    def test_required_field(self):
        self.profile(field_rule_ids=self.field_rule('function', 'required'))
        self.assertTrue(self.Partner.fields_get(['function'])['function']['required'])
        with self.assertRaises(ValidationError):
            self.Partner.create({'name': 'New'})
        with self.assertRaises(ValidationError):
            self.target.write({'function': False})
        self.target.write({'name': 'Changed'})
        self.Partner.create({'name': 'New', 'function': 'Seller'})

    def test_field_of_another_model(self):
        with self.assertRaises(ValidationError):
            self.profile(field_rule_ids=[Command.create({
                'model_id': self.env['ir.model']._get_id('res.partner.category'),
                'field_id': self.env['ir.model.fields']._get('res.partner', 'ref').id})])
