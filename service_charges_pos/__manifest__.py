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
    'name': 'Service Charges POS',
    'version': '20.0.1.0.0',
    'category': 'Point of Sale',
    'summary': "Add service charges to POS orders, globally or per session "
               "- POS Service Charge, Odoo20 POS Service Charge",
    'description': """
    Service Charges POS allows you to add a service charge to Point of Sale
    orders. Key features:
    * Enable service charges globally or per session.
    * Set the service charge as a fixed amount or a percentage of the order
      total.
    * Choose the service product used for the service charge line.
    * Apply and adjust the service charge dynamically from the POS using the
      Service Charge button.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['point_of_sale', 'product'],
    'data': [
        'data/product_product_data.xml',
        'views/pos_config_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'service_charges_pos/static/src/js/service_charge_button.js',
            'service_charges_pos/static/src/xml/service_charge_button.xml',
        ],
        'web.assets_tests': [
            'service_charges_pos/static/tests/tours/service_charge_tour.js',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': False,
}
