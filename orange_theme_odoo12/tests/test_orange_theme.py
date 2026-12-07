# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestOrangeTheme(HttpCase):
    """Basic checks for the Outrageous Orange backend theme."""

    def test_01_login_page_customized(self):
        """The login view extension must render the themed buttons."""
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn('cybro-login-btn', response.text)

    def test_02_login_view_is_active(self):
        """The inherited login view must exist and be active."""
        view = self.env.ref('orange_theme_odoo12.login_templated_ext')
        self.assertTrue(view.active)
        self.assertEqual(view.inherit_id, self.env.ref('web.login'))

    def test_03_backend_assets_compile(self):
        """Backend SCSS must compile without errors and include the navbar fix."""
        bundle = self.env['ir.qweb']._get_asset_bundle(
            'web.assets_backend', css=True, js=False)
        attachment = bundle.css()
        self.assertFalse(bundle.css_errors, bundle.css_errors)
        css = attachment.raw.decode().replace(' ', '')
        self.assertIn('--o-navbar-background:#ffffff', css)

    def test_04_frontend_assets_compile(self):
        """Frontend SCSS must compile without errors."""
        bundle = self.env['ir.qweb']._get_asset_bundle(
            'web.assets_frontend', css=True, js=False)
        bundle.css()
        self.assertFalse(bundle.css_errors, bundle.css_errors)

    def test_05_backend_loads_for_admin(self):
        """The backend client must load for an authenticated user."""
        self.authenticate('admin', 'admin')
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)

    def test_06_sidebar_tour(self):
        """Hamburger opens and closes the theme sidebar."""
        self.start_tour('/odoo', 'orange_theme_sidebar_tour', login='admin')
