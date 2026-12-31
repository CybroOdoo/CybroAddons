# -*- coding: utf-8 -*-
#############################################################################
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
#    GNU AFFERO GENERAL PUBLIC LICENSE (AFFERO v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Odoo Rental Sales',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': "Helps in rental management for Odoo Community Edition.",
    'description': "This module is intended for Odoo 19 Community Edition only "
                   "and allows businesses to create rental orders, track the "
                   "availability of rental products, and manage rental "
                   "contracts and invoices.",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['product', 'sale_management', 'base'],
    'data': [
        'security/odoo_rental_sales_groups.xml',
        'security/ir.model.access.csv',
        'security/rental_order_contract_security.xml',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'wizard/rental_product_views.xml',
        'views/product_product_views.xml',
        'views/odoo_rental_sales_menus.xml',
        'views/sale_order_views.xml',
        'views/rental_order_contract_views.xml',
        'views/rental_product_category_views.xml',
        'views/rental_product_agreement_views.xml',
        'views/uom_views.xml'
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
    'pre_init_hook': 'pre_init_hook',
}
