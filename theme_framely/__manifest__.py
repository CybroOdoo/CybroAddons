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
{
    'name': 'Theme Framely',
    'version': '20.0.1.0.0',
    'category': 'Theme/eCommerce',
    'summary': 'Theme Framely is a refined eCommerce theme for eyewear and '
               'optical stores, with a face shape finder, mega menus and '
               'a full set of editable snippets.',
    'description': 'Theme Framely gives your online optical store a calm, '
                   'editorial look: warm neutral surfaces, a cognac accent, '
                   'Plus Jakarta Sans headings and a styled shop, product '
                   'page, cart and wishlist. It ships a designed home page, '
                   'About and Help pages, a restyled Contact page, mega '
                   'menus and nineteen snippets such as a hero, category '
                   'cards, Trending Now and Fresh Frames product sections, '
                   'an interactive face shape finder, a brand marquee, '
                   'customer reviews and a newsletter block.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website_sale', 'website_mass_mailing'],
    'data': [
        'data/website_menu_data.xml',
        'views/product_template_views.xml',
        'views/snippets/s_framely_hero.xml',
        'views/snippets/s_framely_categories.xml',
        'views/snippets/s_framely_face_finder.xml',
        'views/snippets/s_framely_try_on.xml',
        'views/snippets/s_framely_styling.xml',
        'views/snippets/s_framely_brands.xml',
        'views/snippets/s_framely_reviews.xml',
        'views/snippets/s_framely_cta_banner.xml',
        'views/snippets/s_framely_newsletter.xml',
        'views/snippets/s_framely_page_header.xml',
        'views/snippets/s_framely_info.xml',
        'views/snippets/snippets.xml',
        'views/layout_templates.xml',
        'views/home_templates.xml',
        'views/about_templates.xml',
        'views/help_templates.xml',
        'views/contact_templates.xml',
        'views/shop_templates.xml',
        'views/product_templates.xml',
        'views/cart_templates.xml',
        'views/checkout_templates.xml',
        'views/wishlist_templates.xml',
        'views/cart_drawer_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_framely/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_framely/static/src/scss/components.scss',
            'theme_framely/static/src/scss/layout.scss',
            'theme_framely/static/src/scss/snippets.scss',
            'theme_framely/static/src/scss/shop.scss',
            'theme_framely/static/src/js/promo_strip.js',
            'theme_framely/static/src/js/face_finder.js',
            'theme_framely/static/src/js/brands_marquee.js',
            'theme_framely/static/src/js/shop_layout_switch.js',
            'theme_framely/static/src/js/cart_drawer.js',
            'theme_framely/static/src/js/wishlist_actions.js',
            'theme_framely/static/src/xml/face_finder.xml',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
