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
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestIrModuleModule(TransactionCase):
    """Test that only a load of Nestora resolves its placeholders."""

    def _load_theme(self, name):
        """Load the theme of a module, with the standard load and the
        placeholder resolution replaced by mocks.

        :param str name: the technical name of the module.
        :return: the mocks of the standard load and of the resolution.
        :rtype: tuple
        """
        module = self.env['ir.module.module'].search([('name', '=', name)])
        website = self.env['website'].create({'name': 'Nestora Load'})
        standard = 'odoo.addons.website.models.ir_module_module.IrModuleModule._theme_load'
        resolve = ('odoo.addons.theme_nestora_home_decor.models.theme_utils.'
                   'ThemeUtils._nestora_resolve_placeholders')
        with patch(standard, return_value=None) as load, patch(resolve) as resolved:
            module._theme_load(website)
        return load, resolved

    def test_load_nestora(self):
        """Loading Nestora runs the standard load, then resolves."""
        load, resolved = self._load_theme('theme_nestora_home_decor')
        load.assert_called_once()
        resolved.assert_called_once()

    def test_load_other_module(self):
        """Loading another theme leaves the Nestora views alone."""
        load, resolved = self._load_theme('website')
        load.assert_called_once()
        resolved.assert_not_called()
