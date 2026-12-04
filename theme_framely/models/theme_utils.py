# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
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
################################################################################
from odoo import models
from odoo.tools import BinaryBytes, file_open

# Product tile look of the Framely shop, wishlist and product snippets: thumbs
# design with 4:3 photos filling the frame (auto-crop), rounded corners and a
# light zoom on hover, ratings, an "Add to Cart" bar revealed over the image on
# hover and a floating wishlist heart.
FRAMELY_TILE_CLASSES = (
    'o_wsale_products_opt_layout_catalog o_wsale_products_opt_design_thumbs '
    'o_wsale_products_opt_name_color_regular '
    'o_wsale_products_opt_name_size_body '
    'o_wsale_products_opt_rounded_4 o_wsale_products_opt_thumb_4_3 '
    'o_wsale_products_opt_thumb_cover '
    'o_wsale_products_opt_img_secondary_show '
    'o_wsale_products_opt_img_hover_zoom_in_light '
    'o_wsale_products_opt_has_cta o_wsale_products_opt_actions_onhover '
    'o_wsale_products_opt_actions_promote o_wsale_products_opt_has_wishlist '
    'o_wsale_products_opt_wishlist_fixed o_wsale_products_opt_has_description '
    'o_wsale_products_opt_has_rating o_wsale_products_opt_cc1'
)

# Placeholders of the theme pages replaced by database ids on theme install:
# the product filters of the home page sections and the newsletter list.
FRAMELY_RECORD_PLACEHOLDERS = {
    'data-filter-id="framely_filter_all"': (
        'data-filter-id', 'website_sale.dynamic_filter_all_products'),
    'data-filter-id="framely_filter_newest"': (
        'data-filter-id', 'website_sale.dynamic_filter_newest_arrivals'),
    'data-list-id="framely_mailing_list"': (
        'data-list-id', 'mass_mailing.mailing_list_data'),
}


class ThemeUtils(models.AbstractModel):
    """Configure the website the way Framely is designed on theme install."""
    _inherit = 'theme.utils'

    def _theme_framely_post_copy(self, mod):
        """Set the header, footer, logo and shop defaults of Framely.

        Everything set here stays editable from the website builder.
        """
        self.enable_view('website.template_header_default')
        self.enable_view('website.template_header_default_align_center')
        self.enable_view('website.header_visibility_fixed')
        self.enable_view('website.footer_custom')
        self.enable_view('website_sale.product_comment')
        self.disable_view('website.header_visibility_standard')
        self.disable_view('website.header_text_element')
        self.disable_view('website.header_call_to_action')
        self.disable_view('website.header_social_links')
        # Always show the cart and wishlist icons, even when empty, as in the
        # Framely design ("Show Empty" header options of the builder).
        self.disable_view('website_sale.header_hide_empty_cart_link')
        self.disable_view('website_sale.header_hide_empty_wishlist_link')
        # Mega menus open on hover and no currency selector, as in the design
        self.enable_view('website.header_hoverable_dropdown')
        self.disable_view('website_sale.header_pricelist_selector')
        # Shop layout of the design: category pills above the grid, and a
        # left filter sidebar with the categories, attributes and price.
        self.enable_view('website_sale.products_categories_top')
        self.enable_view('website_sale.filmstrip_categories_pills')
        self.enable_view('website_sale.products_categories')
        self.enable_view('website_sale.products_categories_list_collapsible')
        self.enable_view('website_sale.products_attributes')
        self.enable_view('website_sale.products_attributes_collapsible')
        self.enable_view('website_sale.filter_products_price')
        # Product page of the design: thumbnails under the image, a Buy Now
        # button, and the frame details in the "About this frame" block.
        self.enable_view('website_sale.carousel_product_indicators_bottom')
        self.disable_view('website_sale.carousel_product_indicators_left')
        self.enable_view('website_sale.product_buy_now')
        self.disable_view('website_sale.product_attributes_body')
        website = self.env.website
        with file_open('theme_framely/static/src/img/logo.svg', 'rb') as logo:
            website.logo = BinaryBytes(logo.read())
        website.write({
            'shop_ppr': 4,
            'shop_gap': '24px',
            'show_category_title': True,
            'shop_opt_products_design_classes': FRAMELY_TILE_CLASSES,
            'wishlist_opt_products_design_classes': FRAMELY_TILE_CLASSES,
            'wishlist_grid_columns': 4,
            'wishlist_gap': '24px',
        })
        self._framely_resolve_placeholders(website)
        self._framely_remove_default_menus(website)

    def _framely_remove_default_menus(self, website):
        """Remove the default Home, Shop and Contact us top menu entries.

        The Framely navigation (Men, Women, Kids, Sunglasses...) replaces
        them; the contact page stays linked from the footer. Only the
        untouched default entries are removed, menus added by the user are
        kept, and any entry can be added back from the menu editor.
        """
        self.env['website.menu'].search([
            ('website_id', '=', website.id),
            ('parent_id', '=', website.menu_id.id),
            ('theme_template_id', '=', False),
            ('url', 'in', ['/', '/shop', '/contactus']),
            ('child_id', '=', False),
            ('mega_menu_content', '=', False),
        ]).unlink()

    def _framely_resolve_placeholders(self, website):
        """Replace the record placeholders of the Framely pages by the ids.

        Page views are static HTML so that the website builder can edit them,
        which means the database ids of the product filters and of the
        newsletter list are only known once the theme is copied on a website.
        """
        replacements = {}
        for placeholder, (attribute, xmlid) in (
                FRAMELY_RECORD_PLACEHOLDERS.items()):
            record = self.env.ref(xmlid, raise_if_not_found=False)
            replacements[placeholder] = '{}="{}"'.format(
                attribute, record.id if record else 0)
        views = self.env['ir.ui.view'].with_context(active_test=False).search([
            ('key', '=like', 'theme_framely.%'),
            ('website_id', '=', website.id),
        ])
        for view in views.filtered(
                lambda v: 'framely_filter_' in (v.arch_db or '')
                or 'framely_mailing_list' in (v.arch_db or '')):
            arch = view.arch_db
            for placeholder, value in replacements.items():
                arch = arch.replace(placeholder, value)
            if arch != view.arch_db:
                # Written as a user change so that a theme update does not
                # bring the placeholders back.
                view.arch = arch
