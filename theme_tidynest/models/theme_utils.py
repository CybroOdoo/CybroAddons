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
import base64

from odoo import models
from odoo.tools import file_open


class ThemeUtils(models.AbstractModel):
    """Configure the website the way TidyNest is designed on theme install."""
    _inherit = 'theme.utils'

    def _theme_tidynest_post_copy(self, mod):
        """Set the header, logo and menu defaults of the TidyNest design.

        Every default is an option of the website builder, so the editor can
        change it afterwards. The theme only decides what a new website
        starts with.
        """
        self._tidynest_configure_header()
        self.enable_view('website.footer_custom')
        # Booking needs a customer account: let visitors create one, unless
        # the administrator chose another way already.
        website = self.env['website'].get_current_website()
        if (website.auth_signup_uninvited or 'b2b') == 'b2b':
            website.auth_signup_uninvited = 'b2c'
        with file_open('theme_tidynest/static/src/img/logo.png', 'rb') as logo:
            website.logo = base64.b64encode(logo.read())
        with file_open('theme_tidynest/static/src/img/favicon-32.png',
                       'rb') as favicon:
            website.favicon = base64.b64encode(favicon.read())
        self._tidynest_resolve_placeholders(website)
        self._tidynest_remove_default_menus(website)

    def _tidynest_configure_header(self):
        """Start from the header of the TidyNest design, all of it standard.

        The header goes away when scrolling down and comes back when scrolling
        up, and keeps the call to action and the text element, which carry the
        booking button and the phone number of the design.
        """
        self.disable_view('website.header_visibility_standard')
        self.enable_view('website.header_visibility_disappears')
        for xml_id in ('website.header_call_to_action',
                       'website.header_text_element'):
            self.enable_view(xml_id)

    def _tidynest_resolve_placeholders(self, website):
        """Replace the record placeholders of the TidyNest views by real ones.

        Page views are static HTML so that the website builder can edit them,
        which means the newsletter list is only known once the theme is on a
        website.

        :param website: the website the theme is installed on.
        """
        mailing_list = self.env.ref(
            'mass_mailing.mailing_list_data', raise_if_not_found=False)
        replacements = {
            'tidynest_mailing_list': str(mailing_list.id if mailing_list else 0),
        }
        views = self.env['ir.ui.view'].with_context(active_test=False).search([
            ('key', '=like', 'theme_tidynest.%'),
            ('website_id', '=', website.id),
        ])
        for view in views.filtered(lambda v: any(
                key in (v.arch_db or '') for key in replacements)):
            arch = view.arch_db
            for placeholder, value in replacements.items():
                arch = arch.replace(placeholder, value)
            # Written as a user change so that a theme update does not bring
            # the placeholders back.
            view.arch = arch

    def _tidynest_remove_default_menus(self, website):
        """Remove the default entries that the TidyNest navigation replaces.

        The navigation is Home, Our Services, Why TidyNest, How It Works and
        Contact. Only untouched default entries are removed.

        :param website: the website the theme is installed on.
        """
        self.env['website.menu'].search([
            ('website_id', '=', website.id),
            ('parent_id', '=', website.menu_id.id),
            ('theme_template_id', '=', False),
            ('url', 'in', ('/contactus', '/blog')),
            ('child_id', '=', False),
        ]).unlink()
