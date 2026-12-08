# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Ashwin T (<https://www.cybrosys.com>)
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
    'name': 'Theme Diva',
    'version': '20.0.1.0.0',
    'category': 'Theme/Corporate',
    'summary': 'Modern eCommerce theme with multiple homepage layouts, landing page, product, blog and store snippets',
    'description': 'Theme Diva is a modern, responsive eCommerce website theme for Odoo.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['website_sale', 'website_blog'],
    'data': [
        'security/ir.access.csv',
        'data/product_featured_data.xml',
        'views/featured_configuration.xml',
        'views/ecommerce_category.xml',
        'views/views.xml',
        'views/customize.xml',
        'views/layout.xml',
        'views/myaccount.xml',
        'views/shop.xml',
        'views/product_view.xml',
        'views/contact.xml',
        'views/product_template_views.xml',
        'views/popular_products_actions.xml',
        'views/popular_products_views.xml',
        'views/index_layout/index_banner.xml',
        'views/index_layout/index_main_product.xml',
        'views/index_layout/index_featured_product.xml',
        'views/index_layout/index_demo.xml',
        'views/index_layout/index_subscribe.xml',
        'views/home_index/banner.xml',
        'views/home_index/popular_product.xml',
        'views/home_index/Featured_product.xml',
        'views/home_index/testimonial.xml',
        'views/home_index/offer.xml',
        'views/home_index/index2_blog.xml',
        'views/diva_index/index3_banner.xml',
        'views/diva_index/index3_product.xml',
        'views/diva_index/index3_store.xml',
        'views/diva_index/index3_gallery.xml',
        'views/diva_index/index3_blog.xml',
        'views/landing_page/landing_features.xml',
        'views/landing_page/landing_demo.xml',
        'views/landing_page/landing_banner.xml',
        'views/landing_page/landing_sponsored.xml',
        'views/landing_page/landing_subscribe.xml',

    ],
    'assets': {
        'web.assets_frontend': [
            'theme_diva/static/src/xml/home_index_blog.xml',
            'theme_diva/static/src/xml/index_layout_blog.xml',
            'theme_diva/static/src/xml/index_featured_products.xml',
            'theme_diva/static/src/xml/index_featured_products2.xml',
            'theme_diva/static/src/xml/index_main_product.xml',
            'theme_diva/static/lib/aos/aos.css',
            'theme_diva/static/src/css/style.css',
            'theme_diva/static/src/css/pluginstyle.css',
            'theme_diva/static/src/css/owl.carousel.min.css',
            'theme_diva/static/src/css/animate.min.css',
            'theme_diva/static/src/css/owl.theme.default.min.css',
            'theme_diva/static/lib/jquery/jquery.min.js',
            'theme_diva/static/lib/owl.carousel/owl.carousel.min.js',
            'theme_diva/static/lib/aos/aos.js',
            'theme_diva/static/src/js/utils.js',
            'theme_diva/static/src/js/index_layout.js',
            'theme_diva/static/src/js/popular_product.js',
            'theme_diva/static/src/js/blog.js',
            'theme_diva/static/src/js/featured_product.js',
            'theme_diva/static/src/js/subscribe.js',
            'theme_diva/static/src/js/index3_product.js',
            'theme_diva/static/src/js/script.js',
        ],
    },
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg'
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
