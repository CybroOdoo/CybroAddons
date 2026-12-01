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
#    This program is distributed in the hope it will be useful,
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
    'name': "Advanced Dynamic Dashboard",
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': """Create Configurable Dashboards Easily.""",
    'description': """Advanced Dynamic Dashboard module allows you to create configurable dashboards easily.""" ,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['web', 'mail'],
    'data': [
        'security/ir.access.csv',
        'views/dashboard_views.xml',
        'views/dynamic_block_views.xml',
        'views/dashboard_menu_views.xml',
        'views/dashboard_theme_views.xml',
        'wizard/dashboard_mail_views.xml',
    ],
    'demo': [
        'demo/dashboard_theme_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'advanced_dynamic_dashboard/static/lib/font-awesome/css/font-awesome.min.css',
            'advanced_dynamic_dashboard/static/lib/bootstrap-icons/font/bootstrap-icons.css',
            'advanced_dynamic_dashboard/static/lib/js/interactjs.js',
            'advanced_dynamic_dashboard/static/lib/js/jspdf.min.js',
            'advanced_dynamic_dashboard/static/lib/js/exceljs.min.js',
            'advanced_dynamic_dashboard/static/lib/js/html2canvas.min.js',
            'advanced_dynamic_dashboard/static/lib/js/html2pdf.bundle.min.js',
            'advanced_dynamic_dashboard/static/src/css/**/*.css',
            'advanced_dynamic_dashboard/static/src/scss/**/*.scss',
            'advanced_dynamic_dashboard/static/src/js/**/*.js',
            'advanced_dynamic_dashboard/static/src/xml/**/*.xml',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': "LGPL-3",
    'application': True,
    'uninstall_hook': 'uninstall_hook',

    'installable': True,
    'auto_install': False,
}
