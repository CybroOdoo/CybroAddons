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
from odoo import models


class IrModuleModule(models.Model):
    """Keep the record links of the Nestora views after a theme update."""
    _inherit = 'ir.module.module'

    def _theme_load(self, website):
        """Resolve the placeholders of the views that the load (re)created.

        The theme post copy only runs when the theme is first applied, so
        views added or reset by a later update are handled here.
        """
        result = super()._theme_load(website)
        if 'theme_nestora_home_decor' in self.mapped('name'):
            self.env['theme.utils']._nestora_resolve_placeholders(website)
        return result
