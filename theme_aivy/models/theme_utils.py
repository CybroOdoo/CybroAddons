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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import models
from odoo.tools import BinaryBytes, file_open


class ThemeUtils(models.AbstractModel):
    """Configure the website the way Aivy is designed on theme install."""
    _inherit = 'theme.utils'

    def _theme_aivy_post_copy(self, mod):
        """Set the header, footer and logo defaults of the Aivy design.

        Everything set here stays editable from the website builder.
        """
        self.enable_view('website.template_header_default')
        self.enable_view('website.template_header_default_align_center')
        self.enable_view('website.header_visibility_fixed')
        self.enable_view('website.header_call_to_action')
        self.enable_view('website.footer_custom')
        self.enable_view('website.option_footer_scrolltop')
        self.disable_view('website.header_visibility_standard')
        self.disable_view('website.header_search_box')
        self.disable_view('website.header_text_element')
        self.disable_view('website.header_social_links')
        website = self.env.website
        with file_open('theme_aivy/static/src/img/logo.png', 'rb') as logo:
            website.logo = BinaryBytes(logo.read())
        self._aivy_remove_default_menus(website)

    def _aivy_remove_default_menus(self, website):
        """Remove the default Shop and Contact us top menu entries.

        The Aivy navigation is Home, Pricing, Process, Portfolio and
        Services; the contact page is reached from the header call to action
        and the footer. Only untouched default entries are removed.
        """
        self.env['website.menu'].search([
            ('website_id', '=', website.id),
            ('parent_id', '=', website.menu_id.id),
            ('theme_template_id', '=', False),
            ('url', 'in', ['/shop', '/contactus']),
            ('child_id', '=', False),
        ]).unlink()
