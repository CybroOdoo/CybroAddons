# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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


class ThemeUtils(models.AbstractModel):
    """Class FugeTheme inherited them.utils with function _theme_fuge_post_copy
    for manipulating views"""
    _inherit = 'theme.utils'

    def _theme_fuge_post_copy(self, mod):
        """Views are manipulated related to the blog post some of them are
        enabled and some of them are disabled"""
        self.enable_view('website_blog.opt_blog_sidebar_show')
        self.disable_view('website_blog.opt_blog_list_view')
        self.enable_view('website_blog.opt_blog_grid_columns_3')
        self.enable_view('website_blog.opt_posts_loop_show_author')
