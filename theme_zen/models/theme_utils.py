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


class ThemeUtils(models.AbstractModel):
    """Configure the website header."""
    _inherit = 'theme.utils'

    def _theme_zen_post_copy(self, mod):
        """Enable the Zen hamburger header after applying the theme."""
        self.enable_view('website.template_header_hamburger')
        self.disable_view('website.header_call_to_action')
        self.enable_view('website.header_visibility_disappears')
        self.disable_view('website.template_header_default')
