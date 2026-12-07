# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
{
    'name': "Outrageous Orange Backend Theme",
    'version': '20.0.1.0.0',
    'category': "Themes/Backend",
    'summary': "Sidebar-based orange backend theme with app search and themed login",
    'description': """Outrageous Orange Backend Theme gives the Odoo 20 backend a clean, modern look built around a vivid orange colour scheme and the Poppins font. It replaces the default home menu with a collapsible sidebar that lists all apps with their icons and lets users search for apps quickly. The top navigation bar, settings page and search panel are restyled to match, and the login page is customised with themed login and debug buttons. The theme is lightweight and needs no configuration after installation.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['web', 'portal',],
    'data': [
        'views/login_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'orange_theme_odoo12/static/src/scss/sidebar.scss',
            'orange_theme_odoo12/static/src/scss/theme_style_backend.scss',
            'orange_theme_odoo12/static/src/xml/styles.xml',
            'orange_theme_odoo12/static/src/xml/top_bar.xml',
            'orange_theme_odoo12/static/src/js/chrome/search_apps.js',
            'orange_theme_odoo12/static/src/js/chrome/sidebar_menus.js'
        ],
        'web.assets_frontend': [
            'orange_theme_odoo12/static/src/scss/theme_style.scss',
        ],
        'web.assets_tests': [
            'orange_theme_odoo12/static/tests/*.js',
        ],
    },
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
