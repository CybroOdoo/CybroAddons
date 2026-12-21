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
    'name': 'Freight Management',
    'version': '20.0.1.0.1',
    'category': 'Inventory/Delivery',
    'summary': 'Leads, shipments, carrier quotes, dispatch, documents and billing '
               'built on standard CRM, Inventory, Purchase, Sales and Accounting',
    'description': """
Freight Management (basic flow)
===============================
Lead -> Shipment -> Carrier quotes -> Book -> Dispatch -> Documents (BOL/POD) -> Billing.

Everything reuses standard Odoo models:

* Leads ............. crm.lead
* Shipment .......... stock.picking (freight operation type)
* Cargo ............. stock.move + product.product / product.category
* Packaging ......... stock.package.type
* Carrier quotes .... purchase.order (RFQ per carrier, booking = confirm)
* Customer pricing .. sale.order
* Invoices / bills .. account.move
* Carriers .......... res.partner (+ carrier portal on their quote requests)
""",
    'author': 'Cybrosys Techno Solutions',
    'depends': ['crm', 'sale_crm', 'sales_team', 'stock', 'purchase', 'account', 'portal'],
    'data': [
        'security/freight_security.xml',
        'security/ir.access.csv',
        'data/freight_data.xml',
        'data/freight_cargo_types_data.xml',
        'data/freight_transport_mode_data.xml',
        'data/freight_dg_class_data.xml',
        'data/freight_migrate_data.xml',
        'report/freight_reports.xml',  # before the e-mail template that attaches it
        'data/mail_template_data.xml',
        'data/portal_entry_data.xml',
        'data/freight_cargo_unlock_data.xml',
        'data/freight_docs_late_data.xml',
        'views/stock_picking_views.xml',
        'views/freight_cargo_unlock_views.xml',
        'views/purchase_order_views.xml',
        'views/res_partner_views.xml',
        'views/freight_quote_request_wizard_views.xml',
        'views/freight_document_reject_wizard_views.xml',
        'views/freight_prepay_override_wizard_views.xml',
        'views/freight_book_override_wizard_views.xml',
        'views/freight_replan_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'views/crm_lead_views.xml',
        'views/account_move_views.xml',
        'views/product_views.xml',
        'views/freight_commodity_views.xml',
        'views/freight_transport_mode_views.xml',
        'views/freight_port_import_views.xml',
        'views/freight_port_views.xml',
        'views/freight_menus.xml',
        'views/freight_dg_approval_views.xml',
        'views/dg_approval_stock_picking_views.xml',
        'views/portal_carrier_templates.xml',
        'views/sale_portal_templates.xml',
        'views/options_page_templates.xml',
        'views/docs_page_templates.xml',
        'views/dates_page_templates.xml',
        'views/dg_upload_templates.xml',
        'views/freight_report_views.xml',
        'report/sale_order_report.xml',
    ],
    'demo': [
        'demo/freight_demo_partners.xml',
        'demo/freight_demo_dg.xml',
        'demo/freight_demo.xml',
        'demo/freight_dg_approval_demo.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'freight_management_system/static/scss/primary_variables.scss',
        ],
        'web.assets_backend': [
            'freight_management_system/static/src/**/*.js',
            'freight_management_system/static/src/**/*.xml',
            'freight_management_system/static/src/**/*.scss',
        ],
        'web.assets_frontend': [
            'freight_management_system/static/portal/carrier_portal.scss',
            'freight_management_system/static/portal/dg_upload.scss',
            'freight_management_system/static/portal/dg_upload.js',
        ],
    },
    'application': True,
    'installable': True,
    'license': 'LGPL-3',

    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'auto_install': False,
    'images': ['static/description/banner.jpg'],
}
