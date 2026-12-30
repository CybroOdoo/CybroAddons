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
    'name': "Add Multiple Items To Cart",
    'version': '20.0.1.0.0',
    'category': 'eCommerce',
    'summary': """Add multiple products to the shopping cart with a single click""",
    'description': """This module introduces a convenient feature that allows users to easily select multiple products and add them to their shopping cart with a single click. This enhancement aims to simplify the shopping experience and save valuable time for users.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website_sale'],
    'data': [
        'views/website_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_add_multiple_items_to_cart/static/src/scss/multi_cart.scss',
            'website_add_multiple_items_to_cart/static/src/js/addMultiItem.js',
        ],
        'web.assets_unit_tests': [
            'website_add_multiple_items_to_cart/static/src/js/addMultiItem.js',
            'website_add_multiple_items_to_cart/static/tests/**/*',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
