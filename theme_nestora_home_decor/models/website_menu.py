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
from odoo.http import request


class WebsiteMenu(models.Model):
    """Keep the Journal menu of the theme active on the blog pages."""
    _inherit = 'website.menu'

    def _is_active(self):
        """Show the Journal menu as active on every page of the blog.

        With a single blog, `/blog` redirects to the blog itself, whose URL
        never matches the one of the menu entry.

        :return: True if the menu entry is the active one.
        :rtype: bool
        """
        journal_menu = self.env.ref(
            'theme_nestora_home_decor.menu_journal', raise_if_not_found=False)
        if (request and journal_menu
                and self.theme_template_id == journal_menu
                and request.httprequest.path.startswith('/blog')):
            return True
        return super()._is_active()
