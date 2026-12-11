# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
    'name': "Theme Livelo",
    'version': "20.0.1.0.0",
    'category': 'Theme/Real Estate',
    'summary': 'Modern real estate and property listing website theme',
    'description': 'Theme Livelo is a modern and versatile website theme '
                   'designed for real estate businesses looking to establish a '
                   'professional online presence.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'website_blog', 'website_sale', 'crm', 'website_mass_mailing'],
    'data': [
        'security/ir.access.csv',
        'data/amenity_data.xml',
        'data/mailing_list_data.xml',
        'views/product_views.xml',
        'views/about_us.xml',
        'views/contact_us.xml',
        'views/footer_template.xml',
        'views/header_templates.xml',
        'views/pricing.xml',
        'views/shop.xml',
        'views/property_detail_page.xml',
        'views/property_listing_page.xml',
        'views/service.xml',
        'views/snippets/snippet_group.xml',
        'views/snippets/home_banner.xml',
        'views/snippets/main_banner.xml',
        'views/snippets/agents.xml',
        'views/snippets/benefits.xml',
        'views/snippets/contact.xml',
        'views/snippets/explore_cities.xml',
        'views/snippets/frequently_questions.xml',
        'views/snippets/location.xml',
        'views/snippets/testimonials.xml',
        'views/snippets/property_list_snippet.xml',
        'views/snippets/blogs_snippet.xml',
        'views/home.xml',
    ],
    'demo': [
        'demo/property_demo.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            "theme_livelo/static/src/css/style.css",
            "theme_livelo/static/lib/swiper/swiper-bundle.min.css",
            "theme_livelo/static/lib/swiper/swiper-bundle.min.js",
            "theme_livelo/static/src/js/swiper.js",

            "theme_livelo/static/src/js/sticky_header.js",
            "theme_livelo/static/src/js/newsletter_clear.js",
            "theme_livelo/static/src/js/property_snippet.js",
            "theme_livelo/static/src/js/property_detail.js",
            "theme_livelo/static/src/js/shop_filter.js",
        ],

        'website.assets_backend': [
            "theme_livelo/static/src/js/welcome_message.js",
        ],
    },
    "license": "LGPL-3",
    'installable': True,
    'auto_install': False,
    'application': False,
    'images': ['static/description/banner.png', 'static/description/theme_screenshot.jpg'],
}
