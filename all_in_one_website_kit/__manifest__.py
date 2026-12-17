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
{
    'name': 'All In One Website Kit',
    'version': '20.0.1.0.0',
    'category': 'Website',
    'summary': """All In One Website Kit, Call for Price, Website Return Order, RMA, Portal Dashboard, Product Attachments, Barcode Product Search, Instagram Feed, WhatsApp Icon, Clear Cart, Odoo20 Website, Odoo 20""",
    'description': """
     Bundles multiple website features into one module: call for price,
     customer geolocation in the portal, customer order comment and rating,
     barcode product search, Instagram feed snippet, portal dashboard, clear
     cart button, custom Contact Us page, hide product variants, product
     attachments, website sale return management and a WhatsApp floating icon.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['sale_management', 'stock', 'project', 'purchase', 'website',
                'website_sale'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'report/sale_return_reports.xml',
        'report/sale_return_templates.xml',
        'views/shop_hide_call_price_templates.xml',
        'views/wishlist_hide_price_templates.xml',
        'views/compare_hide_price_templates.xml',
        'views/call_for_price_views.xml',
        'views/product_template_views.xml',
        'views/geolocation_portal_templates.xml',
        'views/sale_order_views.xml',
        'views/res_config_settings_views.xml',
        'views/customer_order_comment_templates.xml',
        'views/products_barcode_scan_templates.xml',
        'views/portal_dashboard_templates.xml',
        'views/clear_cart_templates.xml',
        'views/website_views.xml',
        'views/website_contact_us_template.xml',
        'views/product_product_views.xml',
        'views/product_attachments_templates.xml',
        'views/website_thankyou_templates.xml',
        'views/sale_return_views.xml',
        'views/sale_return_templates.xml',
        'views/stock_picking_views.xml',
        'views/insta_post_views.xml',
        'views/insta_profile_views.xml',
        'views/carousal_dashboard_templates.xml',
        'views/portal_whatsapp_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            '/web/static/lib/Chart/Chart.js',
            '/all_in_one_website_kit/static/src/js/quagga.js',
            '/all_in_one_website_kit/static/src/js/create_call_price.js',
            '/all_in_one_website_kit/static/src/js/review_and_rating.js',
            '/all_in_one_website_kit/static/src/css/review_and_rating.css',
            '/all_in_one_website_kit/static/src/js/sale_barcode.js',
            '/all_in_one_website_kit/static/src/js/portal_dashboard_graph.js',
            '/all_in_one_website_kit/static/src/js/variants.js',
            '/all_in_one_website_kit/static/src/js/sale_return.js',
            '/all_in_one_website_kit/static/src/js/caroursel.js',
            '/all_in_one_website_kit/static/src/scss/style.scss',
        ],
    },
    'external_dependencies': {
        'python': ['pytz', 'geopy'],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': True,
}
