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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWebsitePreLoaderStyleConfig(TransactionCase):

    def setUp(self):
        super().setUp()
        self.ResConfigSettings = self.env['res.config.settings']
        self.IrConfigParameter = self.env['ir.config_parameter'].sudo()

    def test_default_config_settings(self):
        """Test the default values of website pre-loader configuration."""
        config = self.ResConfigSettings.create({
            'enable_website_pre_loader': True,
            'loader_style': 'dual',
        })
        config.execute()

        enabled = self.IrConfigParameter.get_param(
            'website_pre_loader_style.enable_website_pre_loader')
        style = self.IrConfigParameter.get_param(
            'website_pre_loader_style.loader_style')

        self.assertEqual(enabled, 'True', "Enable preloader should be saved as 'True'")
        self.assertEqual(style, 'dual', "Loader style should be saved as 'dual'")

        config_update = self.ResConfigSettings.create({
            'enable_website_pre_loader': False,
            'loader_style': 'cube',
        })
        config_update.execute()

        enabled_update = self.IrConfigParameter.get_param(
            'website_pre_loader_style.enable_website_pre_loader')
        style_update = self.IrConfigParameter.get_param(
            'website_pre_loader_style.loader_style')

        self.assertFalse(enabled_update,
                         "Enable preloader should be falsy after being disabled")
        self.assertEqual(style_update, 'cube', "Loader style should be saved as 'cube'")

        config_bean_eater = self.ResConfigSettings.create({
            'enable_website_pre_loader': True,
            'loader_style': 'bean_eater',
        })
        config_bean_eater.execute()
        style_bean_eater = self.IrConfigParameter.get_param(
            'website_pre_loader_style.loader_style')
        self.assertEqual(style_bean_eater, 'bean_eater', "Loader style should be saved as 'bean_eater'")
