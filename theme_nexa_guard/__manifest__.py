# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Nexa Guard Theme',
    'version': '20.0.1.0.0',
    'category': 'Theme/Services',
    'summary': 'CCTV surveillance and security services website theme',
    'description': 'A longer description of what this theme provides.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website'],
    'uninstall_hook': 'uninstall_hook',
    'data': [
        'views/header.xml',
        'views/snippets/surveillance_carousel.xml',
        'views/home.xml',
        'views/about_template.xml',
        'views/technology_template.xml',
        'views/services_template.xml',
        'views/faq_template.xml',
        'views/contact_page_template.xml',
        'views/thank_you_template.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_nexa_guard/static/src/js/main.js',
            'theme_nexa_guard/static/src/css/about.css',
            'theme_nexa_guard/static/src/css/contact.css',
            'theme_nexa_guard/static/src/css/faq.css',
            'theme_nexa_guard/static/src/css/home.css',
            'theme_nexa_guard/static/src/css/services.css',
            'theme_nexa_guard/static/src/css/style.css',
            'theme_nexa_guard/static/src/css/technology.css',
        ],
    },
    "images": [
        "static/description/banner.png",
        "static/description/theme_screenshot.jpg",
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
