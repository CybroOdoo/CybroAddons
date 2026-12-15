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
    'name': 'Advanced Quality Management',
    'version': '20.0.1.0.0',
    'summary': 'Quality checks, alerts, Cost of Quality tracking and analytics dashboards for receipts and '
               'manufacturing',
    'description': """
        Advanced quality management for Odoo Community
        - Configure quality teams
        - Set up quality points per product category and operation type
        - Automatic or manual quality check generation
        - Quality alert tracking and root cause analysis
        - Cost of Quality tracking with Excel and PDF export
        - Interactive OWL dashboards with Chart.js analytics
    """,
    'author': "Cybrosys Techno Solutions",
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'category': 'Operations/Quality',
    # purchase_stock: purchase order warning and quality checks on receipts created from purchase orders
    # sale_stock: stock.picking.sale_id (sale order of customer returns / external failure costs)
    'depends': ['mail', 'stock', 'mrp', 'purchase_stock', 'sale_stock'],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'data/mail_template_data.xml',
        'views/quality_cost_prevention_views.xml',
        'views/quality_cost_appraisal_views.xml',
        'views/quality_cost_internal_failure_views.xml',
        'views/quality_cost_external_failure_views.xml',
        'views/quality_cost_views.xml',
        'views/quality_team_views.xml',
        'views/quality_point_views.xml',
        'views/quality_prediction_templates.xml',
        'views/quality_check_views.xml',
        'views/quality_alert_views.xml',
        'wizard/quality_alert_action_wizard_views.xml',
        'wizard/quality_check_wizard_views.xml',
        'views/stock_picking_views.xml',
        'views/mrp_production_views.xml',
        'views/product_template_views.xml',
        'views/quality_dashboard_views.xml',
        'views/res_config_settings_views.xml',
        'views/purchase_order_views.xml',
        'views/res_partner_views.xml',
        'wizard/quality_scan_qr_wizard_views.xml',
        'views/quality_menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'advanced_quality_management/static/src/css/quality_dashboard.css',
            'advanced_quality_management/static/src/js/quality_dashboard.js',
            'advanced_quality_management/static/src/xml/quality_dashboard.xml',
            'advanced_quality_management/static/src/css/quality_coq_dashboard.css',
            'advanced_quality_management/static/src/js/quality_coq_dashboard.js',
            'advanced_quality_management/static/src/xml/quality_coq_dashboard.xml',
            'advanced_quality_management/static/src/js/barcode_scan_field.js',
            'advanced_quality_management/static/src/xml/barcode_scan_field.xml',
        ],
    },
    'external_dependencies': {
        'python': ['qrcode', 'xlsxwriter', 'pillow'],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
    'images': ['static/description/banner.jpg'],
}
