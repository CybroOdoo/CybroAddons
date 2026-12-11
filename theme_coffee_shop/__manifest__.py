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
    'name': 'Theme Coffee Shop',
    'version': '20.0.1.0.0',
    'category': 'Theme/eCommerce',
    'summary': 'A Captivating and Practical E-Commerce Theme for Coffee Shops',
    'description': """
Theme Coffee Shop
=================
A captivating and practical e-Commerce theme crafted exclusively for coffee shops.
Features:
- Full-featured drag-and-drop snippets (Hero with expanding cards, About Us, Menu highlights, Dynamic Best Sellers, Barista Team, Testimonials, Book a Table).
- Complete Table Booking Reservation model with backend workflow and frontend AJAX integration.
- Responsive modern coffee shop design.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'website_sale', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/snippets.xml',
        'views/pages.xml',
        'views/table_booking_views.xml',
        'views/header.xml',
        'views/footer.xml',
        'views/contact_us.xml',
        'views/cart_lines.xml',
        'views/shop.xml',
        'views/about_us.xml',
        'views/feature.xml',
        'views/menu_page.xml',
        'data/website_menu_data.xml',
    ],
    'demo': [
        'data/product_data.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_coffee_shop/static/src/css/style.css',
            'theme_coffee_shop/static/src/js/coffee_shop.js',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/theme_screenshot.jpg'
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False
}
