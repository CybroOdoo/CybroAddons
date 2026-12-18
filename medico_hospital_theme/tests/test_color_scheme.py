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
from unittest.mock import MagicMock, patch

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestColorSchemeBundle(TransactionCase):

    def _dark_css(self):
        bundle = self.env['ir.qweb']._get_asset_bundle('web.assets_web_dark', js=False)
        css = bundle.css().raw.decode()
        self.assertEqual(bundle.css_errors, [])
        return css

    def test_dark_bundle_uses_dark_palette(self):
        css = self._dark_css()
        self.assertIn('color-scheme: dark', css)
        self.assertIn('--ht-page: #1c1c1c', css)

    def test_dark_bundle_compiles_with_custom_accent(self):
        """The accent file derives dark values with if($o-hospital-dark, ...)."""
        self.env['res.config.settings'].create({'medico_hospital_theme_accent_color': '#6d28d9'}).execute()
        css = self._dark_css()
        # Primary buttons keep the deep shade of the accent (78% toward black).
        self.assertIn('--ht-action-fill: #551fa9', css.lower())


@tagged('post_install', '-at_install')
class TestColorSchemeCookie(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.theme_user = new_test_user(
            cls.env,
            login='theme_test_user',
            password='theme_test_user',
            groups='base.group_user',
        )

    def _webclient_html(self, scheme=None):
        self.authenticate(self.theme_user.login, 'theme_test_user')
        if scheme:
            self.opener.cookies.set('color_scheme', scheme)
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        return response.text

    def test_light_by_default(self):
        self.assertNotIn('web.assets_web_dark', self._webclient_html())

    def test_dark_cookie_loads_dark_bundle(self):
        self.assertIn('web.assets_web_dark', self._webclient_html('dark'))


@tagged('post_install', '-at_install')
class TestEnterpriseColorScheme(TransactionCase):

    def _color_scheme_for(self, user, cookie_scheme=None):
        mock_req = MagicMock()
        mock_req.httprequest.cookies = {'color_scheme': cookie_scheme} if cookie_scheme else {}
        mock_req.env = self.env(user=user)
        with patch('odoo.addons.medico_hospital_theme.models.ir_http.request', mock_req):
            try:
                with patch('odoo.addons.web_enterprise.models.ir_http.request', mock_req):
                    return self.env['ir.http'].with_user(user).color_scheme()
            except ImportError:
                return self.env['ir.http'].with_user(user).color_scheme()

    def test_cookie_and_enterprise_user_setting(self):
        user = new_test_user(self.env, login='ent_scheme_user', groups='base.group_user')
        if 'color_scheme' not in self.env['res.users.settings']._fields:
            self.assertEqual(self._color_scheme_for(user, 'dark'), 'dark')
            self.assertEqual(self._color_scheme_for(user, 'light'), 'light')
            return

        settings = self.env['res.users.settings']._find_or_create_for_user(user)
        settings.color_scheme = 'light'
        self.assertEqual(self._color_scheme_for(user, 'dark'), 'light')

        settings.color_scheme = 'dark'
        self.assertEqual(self._color_scheme_for(user, 'light'), 'dark')

        settings.color_scheme = 'system'
        self.assertEqual(self._color_scheme_for(user, 'dark'), 'dark')
        self.assertEqual(self._color_scheme_for(user, 'light'), 'light')
