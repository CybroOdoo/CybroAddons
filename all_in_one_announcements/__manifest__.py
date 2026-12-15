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
    'name': 'All In One Announcements',
    'version': '20.0.1.0.0',
    'category': 'Extra Tools',
    'summary': """Track pending work from the systray and email a daily work report to managers.""",
    'description': """The module gives a complete analysis of the work
    progress from a systray announcement icon, listing in-progress project
    tasks, confirmed sale and purchase orders and won CRM leads, and also
    helps to send the work progress through email to the manager.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['project', 'purchase', 'sale', 'crm'],
    'data': ['security/all_in_one_announcements_groups.xml',
             'data/ir_cron_data.xml',
             'data/mail_template_data.xml',
             'views/res_config_settings_views.xml',
             ],
    'assets': {
        'web.assets_backend': [
            'all_in_one_announcements/static/src/js/systray.js',
            'all_in_one_announcements/static/src/css/specs.css',
            'all_in_one_announcements/static/src/xml/announcement_templates.xml',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
