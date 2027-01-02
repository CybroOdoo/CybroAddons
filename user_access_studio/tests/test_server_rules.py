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
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AccessStudioCase


@tagged('post_install', '-at_install')
class TestServerRules(AccessStudioCase):

    def assertAllowed(self):
        """Everything works for the user when no rule forbids it."""
        self.target.write({'name': 'Changed'})
        self.target.copy()
        self.target.action_archive()
        self.target.action_unarchive()
        self.assertTrue(self.target.export_data(['name'])['datas'])
        self.assertTrue(self.Partner.load(['name'], [['Imported']])['ids'])
        self.Partner.create({'name': 'New'}).unlink()

    def test_without_profile(self):
        self.assertAllowed()

    def test_each_operation(self):
        attempts = {
            'no_create': lambda: self.Partner.create({'name': 'New'}),
            'no_write': lambda: self.target.write({'name': 'Changed'}),
            'no_unlink': lambda: self.target.unlink(),
            'no_copy': lambda: self.target.copy(),
            'no_archive': lambda: self.target.action_archive(),
            'no_import': lambda: self.Partner.load(['name'], [['Imported']]),
            'no_export': lambda: self.target.export_data(['name']),
            'no_read': lambda: self.target.read(['name']),
        }
        profile = self.profile()
        for option, attempt in attempts.items():
            with self.subTest(option=option):
                profile.model_rule_ids = [Command.clear(), *self.model_rule(**{option: True})]
                with self.assertRaisesRegex(AccessError, 'Restricted'):
                    attempt()
                # the other user is not concerned
                self.partner.with_user(self.other_user).write({'comment': option})
        profile.model_rule_ids = [Command.clear()]
        self.assertAllowed()

    def test_import_cannot_create_or_update(self):
        self.profile(model_rule_ids=self.model_rule(is_readonly=True))
        result = self.Partner.load(['name'], [['Imported']])
        self.assertFalse(result['ids'])
        self.assertFalse(self.env['res.partner'].search_count([('name', '=', 'Imported')]))

    def test_archive_by_write(self):
        self.profile(model_rule_ids=self.model_rule(no_archive=True))
        with self.assertRaises(AccessError):
            self.target.write({'active': False})
        self.target.write({'name': 'Still editable'})

    def test_write_through_another_record(self):
        """A one2many command must not get around the rule."""
        self.env['res.partner'].create({'name': 'Child', 'parent_id': self.partner.id})
        self.profile(model_rule_ids=self.model_rule(no_create=True, no_unlink=True))
        with self.assertRaises(AccessError):
            self.target.write({'child_ids': [Command.create({'name': 'Second child'})]})
        with self.assertRaises(AccessError):
            self.target.write({'child_ids': [Command.delete(self.partner.child_ids.id)]})

    def test_readonly_system(self):
        self.profile(is_readonly=True)
        self.assertEqual(self.target.name, 'Target')
        for attempt in (
            lambda: self.target.write({'name': 'Changed'}),
            lambda: self.Partner.create({'name': 'New'}),
            lambda: self.target.unlink(),
            lambda: self.env['res.partner.category'].with_user(self.user).create({'name': 'Tag'}),
            lambda: self.target.message_post(body='Hello'),
        ):
            with self.assertRaises(AccessError):
                attempt()
        # the interface still works
        self.env['res.users.settings'].with_user(self.user)._find_or_create_for_user(self.user)
        self.env['res.users'].with_user(self.user).context_get()

    def test_record_limit(self):
        visible = self.env['res.partner'].create({'name': 'Visible', 'function': 'Seller'})
        self.profile(record_rule_ids=self.record_rule("[('function', '=', 'Seller')]"))
        found = self.Partner.search([('id', 'in', (self.partner | visible).ids)])
        self.assertEqual(found, visible)
        for attempt in (
            lambda: self.target.read(['name']),
            lambda: self.target.write({'name': 'Changed'}),
            lambda: self.target.unlink(),
        ):
            with self.assertRaisesRegex(AccessError, 'Restricted'):
                attempt()
        visible.with_user(self.user).write({'name': 'Changed'})
        # their own contact stays readable, or the interface would not start
        self.assertTrue(self.user.partner_id.with_user(self.user).read(['name']))

    def test_record_limit_edit_only(self):
        self.profile(record_rule_ids=self.record_rule(
            "[('user_id', '=', user.id)]", for_read=False, for_unlink=False))
        self.assertEqual(self.target.name, 'Target')
        with self.assertRaises(AccessError):
            self.target.write({'name': 'Changed'})
        self.partner.user_id = self.user
        self.target.write({'name': 'Changed'})

    def test_limits_add_up(self):
        """Two profiles leave only the records both of them accept."""
        both, one = self.env['res.partner'].create([
            {'name': 'Both', 'function': 'Seller', 'city': 'Kochi'}, {'name': 'One', 'function': 'Seller'}])
        self.profile(record_rule_ids=self.record_rule("[('function', '=', 'Seller')]"))
        self.profile(record_rule_ids=self.record_rule("[('city', '=', 'Kochi')]"))
        self.assertEqual(self.Partner.search([('id', 'in', (both | one).ids)]), both)

    def test_invalid_filter_is_refused(self):
        for domain in ("[('no_such_field', '=', 1)]", "[('name', '=', missing)]", "nonsense("):
            with self.subTest(domain=domain), self.assertRaises(ValidationError):
                self.profile(record_rule_ids=self.record_rule(domain))

    @mute_logger('odoo.addons.user_access_studio.models.base')
    def test_broken_filter_blocks(self):
        """A filter broken later, by an uninstall for example, never opens access."""
        profile = self.profile(record_rule_ids=self.record_rule("[('function', '=', 'Seller')]"))
        self.env.cr.execute(
            "UPDATE access_studio_record_rule SET domain = %s WHERE id = %s",
            ["[('removed_field', '=', 1)]", profile.record_rule_ids.id])
        profile._clear_rules()
        with self.assertRaises(AccessError):
            self.Partner.search([('id', '=', self.partner.id)])
        with self.assertRaises(AccessError):
            self.target.read(['name'])

    def test_never_grants(self):
        portal = self.env['res.users'].create({
            'name': 'Portal', 'login': 'access_studio_portal',
            'group_ids': [Command.set(self.env.ref('base.group_portal').ids)]})
        self.profile(user_ids=[Command.set(portal.ids)], record_rule_ids=self.record_rule('[]'))
        with self.assertRaises(AccessError):
            self.partner.with_user(portal).read(['name'])
        with self.assertRaises(AccessError):
            self.partner.with_user(portal).write({'name': 'Changed'})

    def test_who_and_when(self):
        today = fields.Date.today()
        profile = self.profile(model_rule_ids=self.model_rule(no_write=True))

        def blocked(user=self.user):
            return not self.partner.with_user(user).has_access('write')

        self.assertTrue(blocked())
        profile.date_start = today + timedelta(days=1)
        self.assertFalse(blocked())
        profile.write({'date_start': False, 'date_end': today - timedelta(days=1)})
        self.assertFalse(blocked())
        profile.date_end = today
        self.assertTrue(blocked())
        profile.active = False
        self.assertFalse(blocked())
        profile.write({'active': True, 'user_ids': [Command.clear()]})
        self.assertFalse(blocked())
        profile.group_ids = self.env.ref('base.group_user')
        self.assertTrue(blocked())
        self.assertTrue(blocked(self.other_user))
        admin = self.env.ref('base.user_admin')
        self.assertFalse(blocked(admin), "a profile set on a group spares access administrators")
        self.other_user.group_ids = [Command.link(
            self.env.ref('user_access_studio.group_access_studio_manager').id)]
        self.assertFalse(blocked(self.other_user))

    def test_company(self):
        company = self.env['res.company'].create({'name': 'Second company'})
        self.user.company_ids |= company
        self.profile(company_ids=[Command.set(company.ids)], model_rule_ids=self.model_rule(no_write=True))
        first = self.target.with_context(allowed_company_ids=self.user.company_id.ids)
        self.assertTrue(first.has_access('write'))
        both = self.target.with_context(allowed_company_ids=(self.user.company_id | company).ids)
        self.assertFalse(both.has_access('write'))

    def test_administrator_can_always_undo(self):
        admin = self.env.ref('base.user_admin')
        profile = self.profile(user_ids=[Command.set(admin.ids)], is_readonly=True)
        self.assertFalse(self.partner.with_user(admin).has_access('write'))
        profile.with_user(admin).active = False
        self.assertTrue(self.partner.with_user(admin).has_access('write'))

    def test_profiles_are_private(self):
        profile = self.profile()
        with self.assertRaises(AccessError):
            profile.with_user(self.user).read(['name'])
        with self.assertRaises(AccessError):
            profile.with_user(self.user).write({'active': False})

    def test_protected_models(self):
        for model in ('res.users', 'ir.ui.menu', 'res.company'):
            with self.subTest(model=model), self.assertRaises(ValidationError):
                self.profile(model_rule_ids=self.model_rule(model, no_read=True))
        with self.assertRaises(ValidationError):
            self.profile(model_rule_ids=self.model_rule('access.studio.profile', no_write=True))

    def test_duplicate_profile(self):
        profile = self.profile(model_rule_ids=self.model_rule(no_write=True))
        duplicate = profile.copy()
        self.assertEqual(duplicate.name, 'Restricted (copy)')
        self.assertTrue(duplicate.model_rule_ids.no_write)
