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
    'name': 'Pharmaceutical ERP — Dispatch & Transportation',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Shipments of packed deliveries per customer address, deliveries '
               'split per temperature class, cold-chain checklist, cold boxes and '
               'loggers, qualified transporters, transport documents and seal, '
               'per-product excursion hold, delivery challan and proof of delivery.',
    'description': 'Ships packed customer deliveries per address with cold-chain boxes, loggers '
                   'and pre-loading checklist, qualified transporters, transport documents '
                   'and proof of delivery.',

    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'mail',
        'stock',
        'product_expiry',
        'account',
        'maintenance',
        'pharmaceutical_base',
        'pharma_distribution',
    ],
    'data': [
        'security/ir.access.csv',
        'data/pharma_shipment_data.xml',
        'data/stock_storage_category_data.xml',
        'views/maintenance_equipment_category_views.xml',
        'views/stock_package_type_views.xml',
        'views/stock_storage_category_views.xml',
        'views/pharma_dispatch_checklist_views.xml',
        'views/pharma_transport_contract_views.xml',
        'views/pharma_shipment_views.xml',
        'wizard/pharma_shipment_split_views.xml',
        'views/stock_picking_views.xml',
        'views/res_partner_views.xml',
        'views/pharma_delivery_confirmation_views.xml',
        'views/menus.xml',
        'report/pharma_shipment_reports.xml',
        'report/report_packing_list.xml',
        'report/report_delivery_challan.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pharma_dispatch/static/src/scss/dispatch_checklist.scss',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
