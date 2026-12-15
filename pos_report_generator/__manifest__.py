# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav PP (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
################################################################################
{
    'name': 'POS All in One Report Generator',
    'version': '20.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Generate dynamic POS reports by order, product, category, salesperson and payment, and export them as PDF or XLSX',
    'description': 'A longer description of what this module does.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['point_of_sale'],
    'data': [
        'security/ir.access.csv',
        'report/pos_order_report_templates.xml',
        'views/pos_report_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pos_report_generator/static/src/js/PosReport.js',
            'pos_report_generator/static/src/xml/PosReport.xml',
            'pos_report_generator/static/src/css/pos_report.css',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': False,
}
