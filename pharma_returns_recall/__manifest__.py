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
    'name': 'Pharmaceutical ERP - Returns, Complaints & Recall',
    'version': '19.0.1.0.0',
    'category': 'Manufacturing',
    'summary': (
        'Post-dispatch pharma operations: sales returns, '
        'complaints, and product recalls.'
    ),
    'description': """
Pharmaceutical Returns, Complaints & Recall Management
======================================================
Post-dispatch pharmaceutical quality governance and reverse-logistics control:

* **Sales Returns & QA Disposition:** Routes customer returns to Returns Quarantine with mandatory return reasons, cold-chain excursion and near-expiry checks, QA-gated restocking or controlled destruction, and `to_refund`-aware credit notes.
* **Customer Complaints:** Tracks complaints by severity (Minor, Major, Critical), enforces QA review, and automatically initiates or attaches to open product recalls for Major/Critical defects.
* **Product Recalls:** Manages Class I/II/III recalls with batch and customer traceability (with UoM conversion), retention sample CoA re-testing for manufacturing defects, delivery-linked recovery returns, reconciliation, and witnessed destruction with certificates.
* **Compliance & Traceability:** Integrates with CAPA/Deviations and records a full GMP audit trail.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'stock',
        'sale',
        'account',
        'mail',
        'pharmaceutical_base',
        'pharma_distribution',
        'pharma_dispatch',
        'pharma_traceability_coa',
        'pharma_capa_deviation',
        'pharma_retention_sample',
    ],
    'data': [
        'security/pharma_returns_recall_security.xml',
        'security/ir.model.access.csv',
        'data/pharma_sequence_data.xml',
        'data/stock_location_data.xml',
        'data/pharma_returns_recall_data.xml',
        'data/mail_template_data.xml',
        'views/pharma_complaint_views.xml',
        'views/pharma_recall_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'wizard/pharma_destruction_wizard_views.xml',
        'wizard/pharma_return_reason_wizard_views.xml',
        'report/pharma_recall_report_templates.xml',
        'report/pharma_reports.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}

