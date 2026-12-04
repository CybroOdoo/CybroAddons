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

NESTORA_TILE_CLASSES = (
    'o_wsale_products_opt_layout_catalog '
    'o_wsale_products_opt_design_thumbs '
    'o_wsale_products_opt_name_color_regular '
    'o_wsale_products_opt_rounded_0 o_wsale_products_opt_thumb_4_5 '
    'o_wsale_products_opt_thumb_cover o_wsale_products_opt_has_cta '
    'o_wsale_products_opt_actions_inline o_wsale_products_opt_actions_subtle '
    'o_wsale_products_opt_has_wishlist '
    'o_wsale_products_opt_wishlist_fixed '
    'o_wsale_products_opt_wishlist_fixed_onhover '
    'o_wsale_products_opt_img_secondary_show o_wsale_products_opt_img_hover_zoom_in_light'
)
NESTORA_FAMILIES = ('Furniture', 'Lighting', 'Accessories', 'Textiles')


class ThemeUtils(models.AbstractModel):
    """Configure the website the way Nestora is designed on theme install."""
    _inherit = 'theme.utils'

    def _theme_nestora_home_decor_post_copy(self, mod):
        """Set the header, shop and journal defaults of the Nestora design.

        Everything set here stays editable from the website builder. No
        product, category, review or blog post is created: the shop and the
        journal keep the data of the website.
        """
        self._nestora_configure_views()
        website = self.env.website
        with file_open('theme_nestora_home_decor/static/src/img/logo.png', 'rb') as logo:
            website.logo = BinaryBytes(logo.read())
        with file_open('theme_nestora_home_decor/static/src/img/favicon.ico',
                       'rb') as favicon:
            website.favicon = BinaryBytes(favicon.read())
        website.write({
            'shop_ppr': 3,
            'shop_ppg': 20,
            'shop_gap': '24px',
            'shop_opt_products_design_classes': NESTORA_TILE_CLASSES,
            'wishlist_opt_products_design_classes': NESTORA_TILE_CLASSES,
            'wishlist_grid_columns': 4,
            'wishlist_gap': '24px',
        })
        self.set_page_option('header_overlay', True)
        self._nestora_resolve_placeholders(website)
        self._nestora_remove_default_menus(website)

    def _nestora_configure_views(self):
        """Enable the header, shop and journal options of the design."""
        for xml_id in (
                'website.template_header_default',
                'website.header_visibility_fixed',
                'website.footer_custom',
                'website_sale.products_categories_top',
                'website_sale.filmstrip_categories_pills',
        ):
            self.enable_view(xml_id)
        self._nestora_enable_shop_options()
        for xml_id in (
                'website.header_visibility_standard',
                'website.header_text_element',
                'website.header_social_links',
                'website.header_call_to_action',
                'website_sale.header_hide_empty_cart_link',
                'website_sale.header_hide_empty_wishlist_link',
                'website_sale.products_shop_title',
                'website_blog.opt_blog_cover_post',
                'website_blog.opt_blog_cover_post_fullwidth_design',
                'website_blog.opt_blog_promoted_post',
                'website_blog.opt_blog_page_title',
                'website_blog.opt_blog_sidebar_show',
                'website_blog.opt_posts_loop_show_author',
        ):
            self.disable_view(xml_id)

    def _nestora_enable_shop_options(self):
        """Enable the shop options the design shows: search, the filters of
        the sidebar and the customer reviews that the Ratings option of the
        product cards needs."""
        for xml_id in (
                'website_sale.search',
                'website_sale.products_attributes',
                'website_sale.filter_products_price',
                'website_sale.filter_products_tags',
                'website_sale.product_comment',
        ):
            self.enable_view(xml_id)

    def _nestora_resolve_placeholders(self, website):
        """Replace the record placeholders of the Nestora views by real ones.

        Page views are static HTML so that the website builder can edit them,
        which means the ids of the product filter, of the newsletter list and
        of the categories are only known once the theme is on a website.

        :param website: the website the theme is installed on.
        """
        product_filter = self.env.ref(
            'website_sale.dynamic_filter_all_products',
            raise_if_not_found=False)
        mailing_list = self.env.ref(
            'mass_mailing.mailing_list_data', raise_if_not_found=False)
        replacements = {
            'nestora_filter_all': str(product_filter.id if product_filter else 0),
            'nestora_mailing_list': str(mailing_list.id if mailing_list else 0),
        }
        Category = self.env['product.public.category'].sudo()
        for name in NESTORA_FAMILIES:
            category = Category.search([('name', '=', name)], limit=1)
            replacements['nestora_category_{}'.format(name.lower())] = (
                category.website_url if category else '/shop')
        views = self.env['ir.ui.view'].with_context(active_test=False).search([
            ('key', '=like', 'theme_nestora_home_decor.%'),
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

    def _nestora_remove_default_menus(self, website):
        """Remove the default entries that the Nestora navigation replaces.

        The navigation is Home, Shop, Collections, About and Journal. Only
        untouched default entries are removed.

        :param website: the website the theme is installed on.
        """
        self.env['website.menu'].search([
            ('website_id', '=', website.id),
            ('parent_id', '=', website.menu_id.id),
            ('theme_template_id', '=', False),
            ('url', 'in', ['/blog', '/contactus']),
            ('child_id', '=', False),
        ]).unlink()
