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
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AccessStudioCase


@tagged('post_install', '-at_install')
class TestCheck(AccessStudioCase):

    def check(self, record_id=False, user=None, model='res.partner'):
        check = self.env['access.studio.check'].create({
            'user_id': (user or self.user).id, 'model_id': self.env['ir.model']._get_id(model),
            'record_id': record_id})
        check.action_check()
        self.last_check = check
        return {line.operation: line.reason or line.result for line in check.line_ids}

    def test_explanations(self):
        self.assertEqual(set(self.check().values()), {'allowed'})
        self.assertEqual(self.check(user=self.other_user)['export'], 'Standard access rights of Odoo')
        self.profile(
            name='Assistants', model_rule_ids=self.model_rule(no_unlink=True, no_export=True),
            record_rule_ids=self.record_rule("[('function', '=', 'Seller')]", for_read=False),
            field_rule_ids=self.field_rule('ref'))
        result = self.check()
        self.assertEqual(result['unlink'], 'Access profile: Assistants')
        self.assertEqual(result['export'], 'Access profile: Assistants')
        self.assertEqual(result['write'], 'allowed', "some records can be edited")
        result = self.check(self.partner.id)
        self.assertEqual(result['write'], 'Access profile: Assistants')
        self.assertEqual(result['read'], 'allowed')
        self.assertIn('Assistants', self.last_check.field_summary)
        with self.assertRaises(UserError):
            self.check(999999999)

    def test_check_matches_reality(self):
        """The explanation and the server must never disagree."""
        self.profile(is_readonly=True)
        result = self.check(self.partner.id)
        for operation in ('read', 'write', 'unlink'):
            self.assertEqual(result[operation] == 'allowed', self.target.has_access(operation), operation)

    def test_profiles_on_the_user_form(self):
        profile = self.profile(user_ids=[], model_rule_ids=self.model_rule(no_write=True))
        self.assertTrue(self.target.has_access('write'))
        self.user.access_studio_profile_ids = [Command.link(profile.id)]
        self.assertFalse(self.target.has_access('write'))
        self.user.access_studio_profile_ids = [Command.clear()]
        self.assertTrue(self.target.has_access('write'))
