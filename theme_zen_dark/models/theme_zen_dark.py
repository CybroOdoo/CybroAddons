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


class ThemeZen(models.AbstractModel):
    """Class to inherit theme util to perform post functions."""
    _inherit = 'theme.utils'

    def _theme_zen_dark_post_copy(self, mod):
        """Function to perform on the installation of theme like
           disabling or enabling necessary views
           @param mod: get module data
        """
        self.enable_view('website.template_header_hamburger')
        self.enable_view('website_blog.opt_blog_sidebar_show')
        self.enable_view('website_blog.opt_sidebar_blog_index_tags')
        self.enable_view('website_blog.opt_blog_post_sidebar')
        self.enable_view('website_blog.opt_blog_post_blogs_display')
        self.enable_view('website_blog.opt_blog_list_view')
        self.enable_view('website_sale.add_to_wishlist')
        self.disable_view('website.header_call_to_action')
        self.enable_view('website.header_visibility_disappears')
        self.disable_view('website.template_header_default')
        self.disable_view('website_blog.opt_posts_loop_show_author')
        # Odoo 20 controls product layout through website design classes.
        website = self.env.website
        classes = (website.shop_opt_products_design_classes or '').split()
        list_classes = {'o_wsale_products_opt_design_list', 'o_wsale_products_opt_design_list_large'}
        if list_classes.intersection(classes):
            website.shop_opt_products_design_classes = ' '.join(
                [value for value in classes if value not in list_classes]
                + ['o_wsale_products_opt_design_thumbs']
            )
