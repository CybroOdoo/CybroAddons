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
    'name': 'Pharmaceutical ERP',
    'version': '20.0.1.0.1',
    'category': 'Manufacturing',
    'summary': 'Make medicines and manage their quality, all in one place.',
    'description': """Batch Manufacturing Records with signed steps and
     in-process checks, QC specifications and test orders with automatic
     pass/fail, OOS investigations, yield reconciliation and QA-gated lot
     release, on top of Odoo Manufacturing, Inventory and Purchase.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'mail',
        'mrp',
        'stock',
        'purchase_stock',
        'base_setup',
        'product_expiry',
    ],
    'sequence': 50,
    'data': [
        'security/pharma_groups.xml',
        'security/ir.access.csv',
        'data/pharma_sequences_data.xml',
        'data/pharma_premium_feature_data.xml',
        'views/product_template_views.xml',
        'views/pharma_qc_spec_line_views.xml',
        'views/pharma_qc_spec_views.xml',
        'views/mrp_bom_views.xml',
        'views/stock_move_line_views.xml',
        'views/stock_lot_views.xml',
        'views/pharma_bmr_step_views.xml',
        'views/pharma_ipqc_result_views.xml',
        'views/pharma_bmr_views.xml',
        'views/mrp_production_views.xml',
        'views/pharma_qc_result_line_views.xml',
        'views/pharma_value_source_views.xml',
        'views/pharma_premium_feature_views.xml',
        'views/pharma_qc_test_order_views.xml',
        'views/pharma_oos_investigation_views.xml',
        'views/purchase_order_views.xml',
        'views/res_config_settings_views.xml',
        'views/pharma_menus.xml',
        'views/pharma_reporting_views.xml',
        'wizard/pharma_ai_analysis_wizard_views.xml',
    ],
    'demo': [
        'demo/pharma_demo.xml',
        'demo/pharma_dashboard_demo.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            ('before', 'web/static/src/scss/primary_variables.scss',
             'pharmaceutical_base/static/src/scss/semantic_colors.scss'),
            'pharmaceutical_base/static/src/scss/primary_variables.scss',
        ],
        'web.dark_mode_variables': [
            ('before', 'pharmaceutical_base/static/src/scss/semantic_colors.scss',
             'pharmaceutical_base/static/src/scss/semantic_colors.dark.scss'),
        ],
        'web.assets_backend': [
            'pharmaceutical_base/static/lib/fonts/pharma_fonts.scss',
            'pharmaceutical_base/static/lib/bootstrap-icons/bootstrap-icons.min.css',
            'pharmaceutical_base/static/src/scss/backend_theme.scss',
            'pharmaceutical_base/static/src/scss/qa_ribbon.scss',
            'pharmaceutical_base/static/src/css/pharma_bmr.css',
            'pharmaceutical_base/static/src/components/dashboard/dashboard.scss',
            'pharmaceutical_base/static/src/components/dashboard/dashboard.js',
            'pharmaceutical_base/static/src/components/dashboard/dashboard.xml',
            'pharmaceutical_base/static/src/js/sidebar.js',
            'pharmaceutical_base/static/src/js/search_apps.js',
            'pharmaceutical_base/static/src/js/home_menus.js',
            'pharmaceutical_base/static/src/scss/sidebar.scss',
            'pharmaceutical_base/static/src/xml/side_bar_panel.xml',
            'pharmaceutical_base/static/src/xml/menu_panels.xml',
            'pharmaceutical_base/static/src/xml/home_menus.xml',
            'pharmaceutical_base/static/src/views/widgets/premium_learn_more.js',
            'pharmaceutical_base/static/src/views/widgets/premium_learn_more.xml',
            'pharmaceutical_base/static/src/views/widgets/ai_probability_bar.js',
            'pharmaceutical_base/static/src/views/widgets/ai_probability_bar.xml',
            'pharmaceutical_base/static/src/views/widgets/ai_probability_bar.scss',
        ],
        # The graph view lives in the lazy backend bundle, so its palette patch does too.
        'web.assets_backend_lazy': [
            'pharmaceutical_base/static/src/js/graph_palette.js',
        ],
        'web.assets_web_dark': [
            'pharmaceutical_base/static/src/scss/backend_theme.dark.scss',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'application': True,
}
