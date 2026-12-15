# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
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
#############################################################################
"""Tests for the website pre-loader controller and rendered template."""
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsitePreLoaderStyleController(HttpCase):
    """Tests for the loader_config HTTP route and website template."""

    def setUp(self):
        """Set up test environment."""
        super().setUp()
        self.IrConfigParameter = self.env['ir.config_parameter'].sudo()

    def test_loader_config_route(self):
        """Test the loader_config route returns correct JSON config values."""
        self.IrConfigParameter.set_bool(
            'website_pre_loader_style.enable_website_pre_loader', True)
        self.IrConfigParameter.set_str(
            'website_pre_loader_style.loader_style', 'cube')

        response = self.url_open('/website_pre_loader_style/loader_config')
        self.assertEqual(response.status_code, 200,
                         "loader_config route should return 200")
        self.assertEqual(
            response.json(),
            {'enabled': True, 'loader_style': 'cube'},
            "loader_config should return enabled=True and loader_style='cube'",
        )

        self.IrConfigParameter.set_bool(
            'website_pre_loader_style.enable_website_pre_loader', False)
        self.IrConfigParameter.set_str(
            'website_pre_loader_style.loader_style', 'spinner')

        response_update = self.url_open(
            '/website_pre_loader_style/loader_config')
        self.assertEqual(response_update.status_code, 200,
                         "loader_config route should still return 200 when disabled")
        self.assertEqual(
            response_update.json(),
            {'enabled': False, 'loader_style': 'spinner'},
            "loader_config should return enabled=False and loader_style='spinner'",
        )

    def test_website_preloader_template_rendering(self):
        """Test the rendered website page includes or omits the pre-loader."""
        self.IrConfigParameter.set_bool(
            'website_pre_loader_style.enable_website_pre_loader', True)
        self.IrConfigParameter.set_str(
            'website_pre_loader_style.loader_style', 'cube')

        page = self.url_open('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'id="o_website_preloader"', page.content)
        self.assertIn(
            b'/website_pre_loader_style/static/src/img/cube.png',
            page.content,
        )

        self.IrConfigParameter.set_str(
            'website_pre_loader_style.loader_style', 'bean_eater')
        page_bean = self.url_open('/')
        self.assertIn(
            b'/website_pre_loader_style/static/src/img/bean_eater.png',
            page_bean.content,
        )

        self.IrConfigParameter.set_bool(
            'website_pre_loader_style.enable_website_pre_loader', False)

        page_disabled = self.url_open('/')
        self.assertEqual(page_disabled.status_code, 200)
        self.assertNotIn(b'id="o_website_preloader"', page_disabled.content)
