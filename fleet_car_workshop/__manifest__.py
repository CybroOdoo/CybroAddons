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
    'name': 'Car Workshop',
    'version': '20.0.1.0.0',
    'category': 'Extra Tools',
    'summary': 'Car Workshop, Vehicle Workshop, Garage Management, '
               'Vehicle Repair, Vehicle Service, Fleet Workshop, '
               'Odoo20 Car Workshop, Odoo Garage',
    'description': """
     Manage an automobile workshop in Odoo 20: register vehicles and owners,
     plan and assign repair works in stages, track time spent with timesheets,
     record the materials used and create customer invoices from the
     completed works, with a separate journal for workshop invoicing.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'license': 'LGPL-3',
    'depends': ['fleet', 'stock', 'account'],
    'data': [
        'security/ir.access.csv',
        'data/mail_message_subtype_data.xml',
        'data/ir_cron_data.xml',
        'views/car_workshop_views.xml',
        'views/vehicle_details_views.xml',
        'views/res_config_settings_views.xml',
        'views/material_used_views.xml',
        'views/worksheet_stages_views.xml',
        'views/worksheet_tag_views.xml',
        'views/car_workshop_reports.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': True,
}
