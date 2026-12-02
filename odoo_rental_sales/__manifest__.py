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
    'version': '20.0.1.0.0',
    'category': 'Sales',
    'summary': "Manage rental products, rental orders and rental contracts "
               "with automatic renewal and expiry.",
    'description': "Create rental orders from sales, generate rental contracts "
                   "on confirmation, renew them and expire them automatically.",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['product', 'sale', 'uom', 'mail', 'portal'],
    'data': [
        'security/odoo_rental_sales_groups.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'wizard/rental_product_views.xml',
        'views/product_product_views.xml',
        'views/odoo_rental_sales_menus.xml',
        'views/sale_order_views.xml',
        'views/rental_order_contract_views.xml',
        'views/rental_product_category_views.xml',
        'views/rental_product_agreement_views.xml',
        'views/uom_views.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
