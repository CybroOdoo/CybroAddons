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
    "name": "Theme College",
    "version": "20.0.1.0.0",
    "category": "Theme/Education",
    "summary": "A user-friendly website theme for colleges and educational institutions",
    "description": """An easy-to-use website theme for educational institutions.
    It provides home banner, college location, placement cell and scholarship
    form snippets, custom pages for courses, facilities, gallery and alumni,
    and an image viewer in the gallery.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    "website": "https://www.cybrosys.com",
    "depends": [
        'website',
        'website_livechat',
    ],
    "data": [
        'security/ir.access.csv',
        'views/college_location_views.xml',
        'views/theme_college_menus.xml',
        'views/website_templates.xml',
        'views/theme_college_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_college/static/src/css/theme_college.css',
            'theme_college/static/src/js/college_location.js',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/theme_screenshot.jpg'
    ],
    'icon': 'static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
