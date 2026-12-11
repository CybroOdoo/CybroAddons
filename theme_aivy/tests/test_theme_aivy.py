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

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeAivy(HttpCase):
    """Check that Aivy applies to a website and that its pages render."""

    def setUp(self):
        """Apply the theme to the default website."""
        super().setUp()
        self.website = self.env.ref('website.default_website')
        theme = self.env.ref('base.module_theme_aivy')
        self.website.theme_id = theme
        theme.with_context(website_id=self.website.id)._theme_load(self.website)
        self.env['theme.utils'].with_context(
            website_id=self.website.id)._post_copy(theme)

    def test_pages_render(self):
        """Every Aivy page answers with its own sections."""
        pages = {
            '/': 's_aivy_hero',
            '/pricing': 's_aivy_pricing',
            '/process': 's_aivy_walkthrough',
            '/portfolio': 's_aivy_work_filter',
            '/services': 's_aivy_service_index',
            '/contactus': 's_aivy_contact',
        }
        for url, css_class in pages.items():
            with self.subTest(url=url):
                response = self.url_open(url)
                self.assertEqual(response.status_code, 200)
                self.assertIn(css_class, response.text)

    def test_theme_setup(self):
        """The menu, logo and header call to action follow the design."""
        urls = self.website.menu_id.child_id.mapped('url')
        for url in ['/pricing', '/process', '/portfolio', '/services']:
            self.assertIn(url, urls)
        self.assertNotIn('/contactus', urls)
        self.assertTrue(self.website.logo)
        self.assertIn("Let's connect", self.url_open('/').text)

    def test_assets_compile(self):
        """The frontend stylesheet compiles without errors."""
        bundle = self.env['ir.qweb']._get_asset_bundle(
            'web.assets_frontend',
            assets_params={'website_id': self.website.id})
        bundle.css()
        self.assertFalse(bundle.css_errors)
