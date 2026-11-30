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
"""Module."""
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsitePreLoaderStyleController(HttpCase):

    def setUp(self):
        super().setUp()
        self.IrConfigParameter = self.env['ir.config_parameter'].sudo()

    def test_loader_config_route(self):
        """Test the loader_config JSON route."""
        # Set config parameters
        self.IrConfigParameter.set_param(
            'website_pre_loader_style.enable_website_pre_loader', 'True')
        self.IrConfigParameter.set_param(
            'website_pre_loader_style.loader_style', 'cube')

        response_data = self.make_jsonrpc_request('/website_pre_loader_style/loader_config', {})

        self.assertTrue(response_data.get('enabled'), "Enabled should be True")
        self.assertEqual(response_data.get('loader_style'), 'cube', "Style should be cube")

        # Update and retest
        self.IrConfigParameter.set_param(
            'website_pre_loader_style.enable_website_pre_loader', 'False')
        self.IrConfigParameter.set_param(
            'website_pre_loader_style.loader_style', 'spinner')

        response_data_update = self.make_jsonrpc_request(
            '/website_pre_loader_style/loader_config', {})
        self.assertFalse(response_data_update.get('enabled'), "Enabled should be False")
        self.assertEqual(
            response_data_update.get('loader_style'), 'spinner', "Style should be spinner")

        self.IrConfigParameter.set_param(
            'website_pre_loader_style.enable_website_pre_loader', 'True')
        self.IrConfigParameter.set_param(
            'website_pre_loader_style.loader_style', 'bean_eater')
        response_bean_eater = self.make_jsonrpc_request(
            '/website_pre_loader_style/loader_config', {})
        self.assertEqual(response_bean_eater.get('loader_style'), 'bean_eater')

    def test_res_config_settings_enable_disable(self):
        """Test enabling and disabling through res.config.settings form."""
        # Disable via settings
        settings = self.env['res.config.settings'].create({
            'enable_website_pre_loader': False,
            'loader_style': 'spinner',
        })
        settings.execute()

        # Check that get_values returns False
        values = self.env['res.config.settings'].get_values()
        self.assertFalse(values.get('enable_website_pre_loader'),
                         "enable_website_pre_loader should be False in settings after disabling")

        # Check that controller route returns enabled=False
        response = self.make_jsonrpc_request('/website_pre_loader_style/loader_config', {})
        self.assertFalse(response.get('enabled'),
                         "Route should return enabled=False after disabling in settings")
        self.assertEqual(response.get('loader_style'), 'spinner')

        # Re-enable via settings
        settings = self.env['res.config.settings'].create({
            'enable_website_pre_loader': True,
            'loader_style': 'bean_eater',
        })
        settings.execute()

        values = self.env['res.config.settings'].get_values()
        self.assertTrue(values.get('enable_website_pre_loader'),
                        "enable_website_pre_loader should be True in settings after enabling")

        response = self.make_jsonrpc_request('/website_pre_loader_style/loader_config', {})
        self.assertTrue(response.get('enabled'),
                        "Route should return enabled=True after enabling in settings")
        self.assertEqual(response.get('loader_style'), 'bean_eater')
