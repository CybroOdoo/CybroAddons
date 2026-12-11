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


class ThemeWebsiteMenu(models.Model):
    """Keep the address of OdoNova menus that do not point to a page."""
    _inherit = 'theme.website.menu'

    def _convert_to_base_model(self, website, **kwargs):
        """Adapt the values a theme update writes on the menus of a website."""
        values = super()._convert_to_base_model(website, **kwargs)
        xml_id = self.get_external_id().get(self.id, '')
        if not values or not xml_id.startswith('theme_odonova.'):
            return values
        if not values.get('page_id'):
            # Without it a theme update resets the address to '#'
            values['manual_url'] = self.url
        elif self.copy_ids.filtered(lambda menu: menu.website_id == website):
            # The page gives the address, which the user may have changed
            values.pop('url', None)
        return values
