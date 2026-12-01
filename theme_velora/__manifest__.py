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
    'name': 'Theme Velora',
    'version': '17.0.1.0.0',
    'category': 'Theme/eCommerce',
    'sequence': 0,
    'summary': "Modern and elegant eCommerce theme for luxury and fragrance brands",
    'description': "Theme Velora is a modern and elegant eCommerce theme crafted for "
                   "fragrance and luxury lifestyle brands. The theme is very user-friendly "
                   "and suitable for your eCommerce website.",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website_sale', 'website_sale_wishlist'],
    'data': [
        'views/login_views.xml',
        'views/homepage_views.xml',
        'views/ourstory_views.xml',
        'views/footer_views.xml',
        'views/header_views.xml',
        'views/contactus_views.xml',
        'views/contactus_thanks.xml',
        'views/collections_views.xml',
        'views/bestsellers_views.xml',
        'views/cart_drawer_views.xml',
        'views/sale_confirmation_views.xml',
        'views/shop_views.xml',
        'views/checkout_layout.xml',
        'views/checkout_views.xml',
        'views/portal_layout.xml',
        'views/payment_methods.xml',
        'views/wishlist_views.xml',

        'views/snippets/hero.xml',
        'views/snippets/banner.xml',
        'views/snippets/contact_form.xml',
        'views/snippets/contact_map.xml',
        'views/snippets/home_fragrance_categ.xml',
        'views/snippets/home_why_us.xml',
        'views/snippets/home_faq.xml',
        'views/snippets/home_newsletter.xml',
        'views/snippets/collections.xml',
        'views/snippets/home_collections.xml',
        'views/snippets/home_bestsellers.xml',
        'views/snippets/home_testimonials.xml',
        'views/snippets/about_brand_philosophy.xml',
        'views/snippets/best_sellers.xml',
        'views/snippets/home_about_brand.xml',
        'views/snippets/about_stats.xml',
        'views/snippets/about_story.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_velora/static/src/css/style.css',
            'theme_velora/static/src/css/about.css',
            'theme_velora/static/src/css/cart.css',
            'theme_velora/static/src/scss/footer.scss',
            'theme_velora/static/src/css/collections.css',
            'theme_velora/static/src/css/bestsellers.css',
            'theme_velora/static/src/css/shop.css',
            'theme_velora/static/src/css/checkout.css',
            'theme_velora/static/src/js/header.js',
            'theme_velora/static/src/js/script.js',
            'theme_velora/static/src/js/newsletter.js',
            'theme_velora/static/src/js/cart.js',
            'theme_velora/static/src/js/home_bestsellers.js',
            'theme_velora/static/src/js/page_bestsellers.js',
        ],
    },
    'demo': [
        'data/product_public_category_data.xml',
        'data/product_template_data.xml',
    ],
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'post_init_hook': 'post_init_hook',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
