# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Techno Solutions Pvt. Ltd.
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
    'name': 'Theme Perfume',
    'version': '20.0.1.0.0',
    'category': 'Theme/eCommerce',
    'summary': 'Design Web Pages with theme Perfume',
    'description': 'Theme Perfume is a website theme for Odoo eCommerce, '
                   'designed for businesses that sell perfumes and fragrances.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['website_sale'],
    'data': [
        'data/perfume_contact_us_data.xml',
        'views/snippets/perfume_banner_templates.xml',
        'views/snippets/perfume_gallery_templates.xml',
        'views/snippets/perfume_show_templates.xml',
        'views/snippets/perfume_video_templates.xml',
        'views/snippets/perfume_about_templates.xml',
        'views/snippets/shop_method_templates.xml',
        'views/snippets/new_arrival_templates.xml',
        'views/snippets/perfume_snippets_loaded.xml',
        'views/contact_us_templates.xml',
        'views/shop_templates.xml',
        'views/header_templates.xml',
        'views/footer_templates.xml',
        'views/about_us_template.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            "cts_theme_perfume/static/src/css/style.css",
            'cts_theme_perfume/static/src/xml/new_arrival.xml',
            "cts_theme_perfume/static/src/js/new_arrival.js",
        ],
    },
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
