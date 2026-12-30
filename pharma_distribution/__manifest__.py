# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Pharmaceutical Distribution - Customer Registration, Storage & Expiry Management',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Customer qualification, license checks on sales and expired '
               'stock disposal for the Pharmaceutical ERP suite.',
    'description': """Pharmaceutical customer registration with license documents, a customer portal
     and an approval workflow. Only approved customers can be selected on sale
     orders, deliveries are split by storage condition, and expired lots are
     moved to the disposal location of the warehouse.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'pharmaceutical_base',
        # Shows the Sales app menu, hidden when only `sale` is installed; the
        # license checks of this module run on its quotations and orders.
        'sale_management',
        'sale_stock',
        'stock',
        'product_expiry',
        'account',
        # The customer registration pages are public website pages.
        'website',
        'portal',
        'mail',
        'survey',
        'pharma_traceability_coa',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/pharma_distribution_security.xml',
        'data/pharma_license_scope_data.xml',
        'data/pharma_storage_data.xml',
        'data/ir_sequence_data.xml',
        'data/mail_template_data.xml',
        'data/ir_cron_data.xml',
        'views/customer_views.xml',
        'views/pharma_license_scope_views.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/product_template_views.xml',
        'views/stock_lot_views.xml',
        'views/stock_warehouse_views.xml',
        'views/res_config_settings_views.xml',
        'views/stock_picking_views.xml',
        'views/account_move_views.xml',
        'views/delivery_slip_report_views.xml',
        'views/invoice_report_views.xml',
        'views/package_report_views.xml',
        'views/portal_templates.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/pharma_released_stock_demo.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'assets': {
        'web.assets_frontend': [
            'pharma_distribution/static/src/css/portal_registration.css',
            'pharma_distribution/static/src/js/portal_registration.js',
        ],
    },
    'license': 'LGPL-3',
}
