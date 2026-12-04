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
# pylint: disable=manifest-required-author,missing-module-docstring

{
    'name': 'Avovolt Theme',
    'version': '20.0.1.0.0',
    'category': 'Theme/Energy',
    'summary': 'A modern theme for EV charging solutions.',
    'description': 'A longer description of what this theme provides.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'crm'],
    'uninstall_hook': 'uninstall_hook',
    'data': [
        'views/header.xml',
        'views/home_template.xml',
        'views/about_template.xml',
        'views/technology_template.xml',
        'views/membership_template.xml',
        'views/location_template.xml',
        'views/contact_template.xml',
        'views/login_template.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_avovolt/static/src/css/home.css',
            'theme_avovolt/static/src/css/about.css',
            'theme_avovolt/static/src/css/technology.css',
            'theme_avovolt/static/src/css/membership.css',
            'theme_avovolt/static/src/css/location.css',
            'theme_avovolt/static/src/css/contact.css',
            'theme_avovolt/static/src/css/login.css',
            'theme_avovolt/static/src/js/home.js',
            'theme_avovolt/static/src/js/about.js',
            'theme_avovolt/static/src/js/technology.js',
            'theme_avovolt/static/src/js/membership.js',
            'theme_avovolt/static/src/js/location.js',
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
