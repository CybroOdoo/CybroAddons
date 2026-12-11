# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Configure website defaults when the Bake House theme is copied."""

# pylint: disable=import-error,too-few-public-methods
from odoo import models


class ThemeUtils(models.AbstractModel):
    """Apply Bake House layout defaults to a newly themed website."""

    _inherit = 'theme.utils'

    def _theme_bakehouse_post_copy(self, mod):  # pylint: disable=unused-argument
        """Configure the website the way the Bake House design expects.

        Called once when the theme is installed or switched to. Everything set
        here is a starting point the user can still change from the website
        builder; nothing is locked.
        """
        # ``mod`` is part of the theme.utils hook signature.
        self._reset_default_config()

        # Header: the design's narrow icon rail is a template of this theme's
        # own, so the stock header templates all have to come off first —
        # enable_view only handles that automatically for Odoo's own list.
        for view in self._header_templates:
            self.disable_view(view)
        self.enable_view('theme_bakehouse.template_header_bakehouse_rail')

        # The rail is icon-only: no search box, no call-to-action button and no
        # social icons in the header.
        self.disable_view('website.header_search_box')
        self.disable_view('website.header_call_to_action')
        self.disable_view('website.header_social_links')
        self.disable_view('website.header_text_element')

        # Footer is provided by theme_bakehouse.template_footer_bakehouse
        self.disable_view('website.template_footer_descriptive')
        self.disable_view('website.option_footer_scrolltop')

        # The hero runs full-bleed beside the rail.
        website = self.env['website'].get_current_website()
        homepage = self.env['website.page'].search([
            ('website_id', 'in', [website.id, False]),
            ('url', '=', '/'),
        ], order='website_id desc', limit=1)
        if homepage:
            homepage.header_overlay = True

        self._bakehouse_fix_menu_urls()

    def _bakehouse_fix_menu_urls(self):
        """Re-assert menu URLs that point at a page the theme does not own.

        website.menu.url is computed from page_id / manual_url through an
        inverse. When theme.website.menu is copied onto the website, the copy is
        created with page_id False in the same write as the url, and the inverse
        does not get the chance to resolve it -- the menu ends up as '#'. That
        affects any menu pointing at a page the theme does not ship itself, such
        as Contact pointing at Odoo's own /contactus. Writing the url again here
        lets the inverse find the page.
        """
        website = self.env['website'].get_current_website()
        menus = self.env['theme.website.menu'].search([
            ('copy_ids.website_id', '=', website.id),
        ])
        for theme_menu in menus:
            if not theme_menu.url or theme_menu.url == '#':
                continue
            copies = theme_menu.copy_ids.filtered(
                lambda copy, menu=theme_menu: (
                    copy.website_id == website and copy.url != menu.url
                )
            )
            for copy in copies:
                copy.url = theme_menu.url
