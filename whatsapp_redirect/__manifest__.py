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
    'name': 'Send Whatsapp Message Odoo20',
    'version': '20.0.1.0.0',
    'category': 'Extra Tools',
    'summary': 'WhatsApp Web, WhatsApp Odoo Integration, Odoo WhatsApp Connector, Odoo WhatsApp, '
               'WhatsApp Connector, WhatsApp Integration, WhatsApp, Odoo Apps',
    'description': 'This module helps you to directly send messages to your '
                   'contacts through WhatsApp web.',
    'author': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['contacts'],
    'data': [
        'security/ir.access.csv',
        'views/res_partner_views.xml',
        'wizard/whatsapp_send_message_views.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
