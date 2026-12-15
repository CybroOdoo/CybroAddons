# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.addons.point_of_sale.tests.test_frontend import \
    TestPointOfSaleHttpCommon
from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import AccessError, UserError
from odoo.tools import file_path


@tagged('post_install', '-at_install')
class TestLangSwitchPos(TransactionCase):
    """Server side of the POS language switch: res.users.language_switch."""

    MODULE = 'lang_switch_pos'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('fr_FR')
        cls.pos_user = cls.env['res.users'].create({
            'name': 'Lang Switch POS User',
            'login': 'lang_switch_pos_user',
            'lang': 'en_US',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('point_of_sale.group_pos_user').id,
            ])],
        })

    def test_01_switch_language(self):
        """The user gets the selected language."""
        self.env['res.users'].with_user(self.pos_user).language_switch(
            self.pos_user.id, lang='fr_FR')
        self.assertEqual(self.pos_user.lang, 'fr_FR')

    def test_02_switch_back(self):
        """Switching twice leaves the user on the last selected language."""
        users = self.env['res.users'].with_user(self.pos_user)
        users.language_switch(self.pos_user.id, lang='fr_FR')
        users.language_switch(self.pos_user.id, lang='en_US')
        self.assertEqual(self.pos_user.lang, 'en_US')

    def test_03_partner_language_follows(self):
        """The language ends up on the user's partner as well (standard
        res.users behaviour), so documents printed for the user use it."""
        self.env['res.users'].with_user(self.pos_user).language_switch(
            self.pos_user.id, lang='fr_FR')
        self.assertEqual(self.pos_user.partner_id.lang, 'fr_FR')

    def test_04_other_users_untouched(self):
        """Only the calling user's language changes."""
        admin_lang = self.env.ref('base.user_admin').lang
        self.env['res.users'].with_user(self.pos_user).language_switch(
            self.pos_user.id, lang='fr_FR')
        self.assertEqual(self.env.ref('base.user_admin').lang, admin_lang)

    def test_05_cannot_switch_other_user(self):
        """A POS user cannot change the language of another user."""
        admin = self.env.ref('base.user_admin')
        admin_lang = admin.lang
        with self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.pos_user).language_switch(
                admin.id, lang='fr_FR')
        self.assertEqual(admin.lang, admin_lang)

    def test_06_admin_cannot_switch_other_user(self):
        """Even a user who may edit other users cannot use this method to
        change someone else's language: it only acts on the caller."""
        admin = self.env.ref('base.user_admin')
        with self.assertRaises(AccessError):
            self.env['res.users'].with_user(admin).language_switch(
                self.pos_user.id, lang='fr_FR')
        self.assertEqual(self.pos_user.lang, 'en_US')

    def test_07_inactive_language_rejected(self):
        """A language that is not active cannot be selected."""
        self.assertFalse(self.env['res.lang']._get_code('de_DE'))
        with self.assertRaisesRegex(UserError, 'de_DE is not active'):
            self.env['res.users'].with_user(self.pos_user).language_switch(
                self.pos_user.id, lang='de_DE')
        self.assertEqual(self.pos_user.lang, 'en_US')

    def test_08_unknown_language_rejected(self):
        """A code that is not a language at all is rejected."""
        with self.assertRaisesRegex(UserError, 'not active'):
            self.env['res.users'].with_user(self.pos_user).language_switch(
                self.pos_user.id, lang='xx_XX')
        self.assertEqual(self.pos_user.lang, 'en_US')

    def test_09_asset_files_exist(self):
        """Every file declared in the module assets is shipped with it."""
        for bundle, assets in get_manifest(self.MODULE)['assets'].items():
            for asset in assets:
                self.assertTrue(file_path(asset.replace('/**/*', '')),
                                f'Missing asset file in {bundle}: {asset}')

    def test_10_assets_in_pos_bundle(self):
        """The button and its template are loaded in the POS bundle."""
        bundle_paths = {
            path for path, *_rest in self.env['ir.asset']._get_asset_paths(
                'point_of_sale._assets_pos', {})
        }
        for asset in get_manifest(self.MODULE)['assets'][
                'point_of_sale._assets_pos']:
            self.assertIn(f'/{asset}', bundle_paths,
                          f'{asset} is not in point_of_sale._assets_pos')


@tagged('post_install', '-at_install')
class TestLangSwitchPosTour(TestPointOfSaleHttpCommon):
    """Switch the language from the POS product screen."""

    def test_01_change_language_from_pos(self):
        """The "Change Language" button lists the other active languages
        and saves the selected one on the POS user."""
        self.env['res.lang']._activate_lang('fr_FR')
        self.pos_user.lang = 'en_US'
        self.start_pos_tour('lang_switch_pos_tour')
        self.assertEqual(self.pos_user.lang, 'fr_FR')


@tagged('post_install', '-at_install')
class TestLangSwitchPosTourMobile(TestLangSwitchPosTour):
    """Same tour on a phone-sized screen, where the button sits in the
    Actions popup."""

    browser_size = '375x667'
    touch_enabled = True
    allow_inherited_tests_method = True
