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
#############################################################################
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.medico_hospital_theme.models.res_config_settings import (
    ACCENT_ASSET_URL,
    ACCENT_PARAM,
    DEFAULT_ACCENT,
)


@tagged('post_install', '-at_install')
class TestAccentColor(TransactionCase):

    def _asset(self):
        return self.env['ir.attachment'].sudo()._get_serve_attachment(ACCENT_ASSET_URL)

    def _save(self, color):
        self.env['res.config.settings'].create({'medico_hospital_theme_accent_color': color}).execute()

    def test_asset_exists_after_install(self):
        """The bundle lists the attachment url, so it must always exist."""
        self.assertEqual(len(self._asset()), 1)

    def test_default_keeps_theme_palette(self):
        self._save(DEFAULT_ACCENT)
        content = self._asset().raw.decode()
        self.assertNotIn('$o-brand-primary', content)

    def test_custom_color_written_to_scss(self):
        self._save('#6D28D9')
        self.assertEqual(self.env['ir.config_parameter'].get_str(ACCENT_PARAM), '#6D28D9')
        content = self._asset().raw.decode()
        # Normalised to lowercase and wired into the core brand variable.
        self.assertIn('$o-hospital-accent: #6d28d9;', content)
        self.assertIn('$o-brand-primary: $o-hospital-accent;', content)

    def test_saving_same_color_does_not_rewrite_asset(self):
        self._save('#123456')
        asset = self._asset()
        before = asset.write_date
        self._save('#123456')
        self.assertEqual(asset.write_date, before)

    def test_invalid_colors_rejected(self):
        for value in ('red', '#12345', '#1234567', '#gggggg', 'red;} body{x'):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.env['res.config.settings'].create({'medico_hospital_theme_accent_color': value})

    def test_reset_restores_default(self):
        self._save('#123456')
        settings = self.env['res.config.settings'].create({})
        action = settings.action_medico_hospital_theme_reset_accent()
        self.assertEqual(action, {'type': 'ir.actions.client', 'tag': 'reload'})
        self.assertEqual(self.env['ir.config_parameter'].get_str(ACCENT_PARAM), DEFAULT_ACCENT)
        self.assertNotIn('$o-brand-primary', self._asset().raw.decode())

    def test_corrupt_parameter_falls_back_to_default(self):
        # A hand-edited system parameter must never reach the SCSS compiler.
        self.env['ir.config_parameter'].set_str(ACCENT_PARAM, 'url(evil)')
        self.assertEqual(self.env['res.config.settings']._medico_hospital_theme_get_accent(), DEFAULT_ACCENT)


@tagged('post_install', '-at_install')
class TestAccentColorCompiles(TransactionCase):

    def test_backend_css_bundle_compiles_with_custom_accent(self):
        """A custom accent must produce valid SCSS: compile the real bundle."""
        self.env['res.config.settings'].create({'medico_hospital_theme_accent_color': '#6d28d9'}).execute()
        bundle = self.env['ir.qweb']._get_asset_bundle('web.assets_backend', js=False)
        css = bundle.css().raw.decode()
        self.assertEqual(bundle.css_errors, [])
        self.assertIn('#6d28d9', css.lower())
