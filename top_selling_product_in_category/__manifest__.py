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
    'name': 'Top Selling Products In Category',
    'version': '20.0.1.0.0',
    'category': 'eCommerce',
    'summary': """Show the top-selling products of each category on your website with a snippet, Top Selling Products, Best Sellers, Website Snippet, Product Carousel, Odoo20 eCommerce, Odoo20 Website""",
    'description': """
     Adds a website snippet that showcases the most sold products grouped by
     eCommerce category. Only published products that have been sold are
     shown, ranked by their sales count. Categories with more than four
     products are displayed as a carousel, and each category has a View All
     button that opens the shop filtered on that category, with a breadcrumb
     that leads back to the originating page.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['website_sale'],
    'data': [
        'views/product_breadcrumb_templates.xml',
        'views/top_products_category_wise_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'top_selling_product_in_category/static/src/js/top_selling_products.js',
            'top_selling_product_in_category/static/src/xml/top_products_templates.xml',
            'top_selling_product_in_category/static/src/css/products_carousel.css',
        ],
        'web.assets_tests': [
            'top_selling_product_in_category/static/tests/tours/top_selling_product_in_category_tour.js',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': False,
}
