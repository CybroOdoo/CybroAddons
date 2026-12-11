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
from odoo.tools import BinaryBytes, file_open


class ThemeUtils(models.AbstractModel):
    """Configure the website the way OdoNova is designed on theme install."""
    _inherit = 'theme.utils'

    def _theme_odonova_post_copy(self, mod):
        """Set the header, footer, logo and menu defaults of the design.

        Everything set here stays editable from the website builder.
        """
        self.enable_view('website.template_header_default')
        self.enable_view('website.template_header_default_align_center')
        self.enable_view('website.header_visibility_fixed')
        self.enable_view('website.header_call_to_action')
        self.enable_view('website.footer_custom')
        self.disable_view('website.header_visibility_standard')
        self.disable_view('website.header_search_box')
        self.disable_view('website.header_text_element')
        self.disable_view('website.header_social_links')
        website = self.env.website
        with file_open('theme_odonova/static/src/img/logo.png', 'rb') as logo:
            website.logo = BinaryBytes(logo.read())
        self._odonova_remove_default_menus(website)

    def _odonova_remove_default_menus(self, website):
        """Remove the default Home and Contact us top menu entries.

        The logo leads home and the contact page has its own header button.
        Entries of other applications, such as Shop, are kept.
        """
        self.env['website.menu'].search([
            ('website_id', '=', website.id),
            ('parent_id', '=', website.menu_id.id),
            ('theme_template_id', '=', False),
            ('url', 'in', ['/', '/contactus']),
            ('child_id', '=', False),
        ]).unlink()
