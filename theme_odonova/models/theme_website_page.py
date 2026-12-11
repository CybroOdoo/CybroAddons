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


class ThemeWebsitePage(models.Model):
    """Keep the address of the OdoNova pages of a website."""
    _inherit = 'theme.website.page'

    def _convert_to_base_model(self, website, **kwargs):
        """Leave the address of an existing page alone on a theme update.

        Writing it again would turn '/about_us', the address published in
        version 19.0, into '/about-us'.
        """
        values = super()._convert_to_base_model(website, **kwargs)
        xml_id = self.get_external_id().get(self.id, '')
        if (values and xml_id.startswith('theme_odonova.')
                and self.copy_ids.filtered(
                    lambda page: page.website_id == website)):
            values.pop('url', None)
        return values
