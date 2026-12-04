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
{
    'name': 'Theme Nestora',
    'version': '20.0.1.0.0',
    'category': 'Theme/eCommerce',
    'summary': 'A warm, editorial eCommerce theme for home decor, furniture '
               'and interior design stores.',
    'description': 'Theme Nestora gives a home decor brand a complete online '
                   'store: a full-bleed home page, collections, about, FAQ '
                   'and legal pages, built from editable snippets. The header '
                   'starts transparent over the imagery and contracts into a '
                   'floating bar on scroll. The shop, product page, cart, '
                   'checkout, wishlist, journal and newsletter are the '
                   'standard eCommerce, Blog and Email Marketing features, '
                   'restyled, with bag and wishlist drawers and a product '
                   'quick view.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website_sale', 'website_blog', 'website_mass_mailing'],
    'data': [
        'views/snippets/s_nestora_sections.xml',
        'views/snippets/s_nestora_newsletter_block.xml',
        'views/snippets/snippets.xml',
        'views/layout_templates.xml',
        'views/home_templates.xml',
        'views/collections_templates.xml',
        'views/about_templates.xml',
        'views/faqs_templates.xml',
        'views/contact_templates.xml',
        'views/privacy_templates.xml',
        'views/terms_templates.xml',
        'views/shop_templates.xml',
        'views/cart_templates.xml',
        'views/journal_templates.xml',
        'views/drawer_templates.xml',
        'data/website_menu_data.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_nestora_home_decor/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_nestora_home_decor/static/src/scss/base.scss',
            'theme_nestora_home_decor/static/src/scss/components.scss',
            'theme_nestora_home_decor/static/src/scss/header.scss',
            'theme_nestora_home_decor/static/src/scss/footer.scss',
            'theme_nestora_home_decor/static/src/scss/snippets.scss',
            'theme_nestora_home_decor/static/src/scss/inner_pages.scss',
            'theme_nestora_home_decor/static/src/scss/store_ui.scss',
            'theme_nestora_home_decor/static/src/scss/shop.scss',
            'theme_nestora_home_decor/static/src/js/*.js',
        ],
        'website.website_builder_assets': [
            'theme_nestora_home_decor/static/src/js/builder/*.js',
            'theme_nestora_home_decor/static/src/xml/builder/*.xml',
        ],
        'website.assets_inside_builder_iframe': [
            'theme_nestora_home_decor/static/src/scss/edit_mode.edit.scss',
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
