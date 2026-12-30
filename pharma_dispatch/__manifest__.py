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
    'name': 'Pharmaceutical ERP - Dispatch & Transportation',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Shipments of packed deliveries per customer address, deliveries '
               'split per temperature class, cold-chain checklist, cold boxes and '
               'loggers, qualified transporters, transport documents and seal, '
               'per-product excursion hold, delivery challan and proof of delivery.',
    'description': """Phase 3 — Dispatch and Transportation of finished goods.

Every product belongs to one temperature class (Ambient 15–25 °C, Cold
2–8 °C, ...) whose range lies inside the product's own range, and customer
deliveries are split per class, so one sales order gives a few deliveries.
A shipment serves one customer address. A delivery packed for the first time
joins the draft shipment already serving its customer address, or gets its
own draft shipment; deliveries can also be selected on a shipment by hand (by
their delivery order number). Delivery orders to customers are validated
by the shipment's Dispatch, never by hand. The shipment shows one line per delivery with its packages
and logger. Deliveries not packed in time move to a new shipment.
Cold-chain deliveries travel in cold boxes qualified for their class, with
a logger, after the vehicle passed the pre-loading checklist. Temperatures
are recorded by cold storage monitoring and only shown on the shipment; a
reading outside the class range is an alert; only the products outside
their own range are put on hold for QA. The journey closes with the proof
of delivery; packing list and delivery challan are printed from the
shipment.""",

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
        'security/ir.model.access.csv',
        'security/pharma_dispatch_security.xml',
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
