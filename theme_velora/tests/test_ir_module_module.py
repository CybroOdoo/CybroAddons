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

from unittest.mock import MagicMock, patch

from odoo.addons.website.models.ir_module_module import \
    IrModuleModule as WebsiteModule
from odoo.tests import TransactionCase, tagged

from .. import post_init_hook


@tagged('-at_install', 'post_install')
class TestThemeVeloraModule(TransactionCase):
    """Ensure the theme-specific load and unload hooks remain isolated."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()
        cls.theme_module = cls.env['ir.module.module'].search(
            [('name', '=', 'theme_velora')], limit=1)
        cls.other_module = cls.env['ir.module.module'].search(
            [('name', '!=', 'theme_velora')], limit=1)

    def test_theme_load_sets_the_default_logo(self):
        """Loading Velora assigns its bundled logo to the selected website."""
        with patch.object(WebsiteModule, '_theme_load', return_value='loaded'):
            self.theme_module._theme_load(self.website)

        self.assertTrue(self.website.logo)

    def test_theme_load_ignores_other_themes(self):
        """Only Velora changes the website logo."""
        self.website.logo = False

        with patch.object(WebsiteModule, '_theme_load', return_value='loaded'):
            self.other_module._theme_load(self.website)

        self.assertFalse(self.website.logo)

    def test_theme_load_handles_an_unavailable_logo(self):
        """A missing logo does not prevent Odoo from loading the theme."""
        self.website.logo = False
        with patch.object(WebsiteModule, '_theme_load', return_value='loaded'), \
                patch(
                    'odoo.addons.theme_velora.models.ir_module_module.file_open',
                    side_effect=OSError('logo unavailable')):
            self.theme_module._theme_load(self.website)

        self.assertFalse(self.website.logo)

    def test_theme_unload_removes_only_velora_records(self):
        """Unloading Velora removes its menus and views, but not unrelated ones."""
        velora_menu = self.env['website.menu'].create({
            'name': 'Velora bestsellers',
            'url': '/bestsellers',
            'website_id': self.website.id,
        })
        unrelated_menu = self.env['website.menu'].create({
            'name': 'Unrelated menu',
            'url': '/unrelated',
            'website_id': self.website.id,
        })
        velora_view = self.env['ir.ui.view'].create({
            'name': 'Velora test view',
            'type': 'qweb',
            'key': 'theme_velora.test_view',
            'arch': '<t t-name="theme_velora.test_view"/>',
        })
        unrelated_view = self.env['ir.ui.view'].create({
            'name': 'Unrelated test view',
            'type': 'qweb',
            'key': 'test.unrelated_view',
            'arch': '<t t-name="test.unrelated_view"/>',
        })

        with patch.object(WebsiteModule, '_theme_unload',
                          return_value='unloaded'):
            self.theme_module._theme_unload(self.website)

        self.assertFalse(velora_menu.exists())
        self.assertTrue(unrelated_menu.exists())
        self.assertFalse(velora_view.exists())
        self.assertTrue(unrelated_view.exists())

    def test_theme_unload_ignores_other_themes(self):
        """Unloading another theme does not delete Velora-specific records."""
        menu = self.env['website.menu'].create({
            'name': 'Velora collections',
            'url': '/collections',
            'website_id': self.website.id,
        })

        with patch.object(WebsiteModule, '_theme_unload',
                          return_value='unloaded'):
            self.other_module._theme_unload(self.website)

        self.assertTrue(menu.exists())


@tagged('-at_install', 'post_install')
class TestThemeVeloraPostInitHook(TransactionCase):
    """The install hook has to apply the logo without ever breaking install."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.websites = cls.env['website'].search([])

    def test_hook_applies_the_logo_to_every_website(self):
        """Installing the theme stamps the bundled logo on all websites."""
        self.websites.write({'logo': False})

        post_init_hook(self.env)

        self.assertTrue(all(self.websites.mapped('logo')))
        # Every website gets the same bundled file, not a per-site value.
        self.assertEqual(len(set(self.websites.mapped('logo'))), 1)

    def test_hook_survives_an_unreadable_logo(self):
        """A missing logo.png must not abort module installation."""
        self.websites.write({'logo': False})

        with patch('odoo.addons.theme_velora.file_open',
                   side_effect=OSError('logo unavailable')):
            post_init_hook(self.env)

        self.assertFalse(any(self.websites.mapped('logo')))

    def test_hook_handles_a_database_without_websites(self):
        """With no website records the hook returns quietly."""
        empty_env = MagicMock()
        empty_env.__getitem__.return_value.search.return_value = []

        # Must not raise, and must not attempt to write anything.
        post_init_hook(empty_env)

        empty_env.__getitem__.return_value.search.assert_called_once_with([])
