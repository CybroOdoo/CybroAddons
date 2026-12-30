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
    'name': 'Pharmaceutical ERP - Traceability, CoA & Audit Trail',
    'version': '19.0.1.0.1',
    'category': 'Manufacturing',
    'summary': 'Certificate of Analysis, Batch Genealogy and Audit Trail for '
               'the Pharmaceutical ERP suite.',
    'description': """Certificate of Analysis, batch genealogy and audit trail for the Pharmaceutical ERP.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'mail',
        'stock',
        'mrp',
        'purchase_stock',
        'pharmaceutical_base',
        'pharma_capa_deviation',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/pharma_sequences_data.xml',
        'reports/pharma_coa_report.xml',
        'views/pharma_coa_views.xml',
        'views/audit_trail_views.xml',
        'views/stock_lot_genealogy_views.xml',
        'views/mrp_production_views.xml',
        'views/pharma_qa_release_views.xml',
        'views/menus.xml',
        'views/pharma_reporting_views.xml',
    ],
    'demo': [
        'demo/pharma_traceability_coa_demo.xml',
    ],

    'assets': {
        'web.report_assets_common': [
            'pharma_traceability_coa/static/src/css/pharma_coa_report.css',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'post_init_hook': 'post_init_hook',
    'license': 'LGPL-3',
}
