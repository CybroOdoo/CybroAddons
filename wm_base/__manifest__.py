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
    'name': 'Waste Management Base',
    'version': '20.0.1.0.0',
    'category': 'Operations/Waste Management',
    'summary': 'Base module for Waste Management',
    'description': 'Base module for Waste Management operations, compliance, and digital signatures.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'mail',
        'portal',
        'product',
        'web',
    ],
    'external_dependencies': {
        # reportlab: PDF generation for signed documents; pillow: image/signature processing.
        'python': ['reportlab', 'pillow'],
    },
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'data/decimal_precision_data.xml',
        'data/waste_category_data.xml',
        'data/waste_material_data.xml',
        'data/wm_signature_sequence_data.xml',
        'data/wm_signature_mail_template_data.xml',
        'wizards/wm_signature_request_wizard_views.xml',
        'wizards/wm_premium_feature_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'views/webclient_login_templates.xml',
        'views/wm_dashboard_views.xml',
        'views/menu_views.xml',
        'views/wm_audit_log_views.xml',
        'views/product_template_views.xml',
        'views/wm_waste_category_views.xml',
        'views/wm_waste_material_views.xml',
        'views/wm_container_type_views.xml',
        'views/wm_compliance_code_views.xml',
        'views/wm_disposal_facility_views.xml',
        'views/wm_category_billing_rule_views.xml',
        'views/wm_signature_role_views.xml',
        'views/wm_signature_template_views.xml',
        'views/wm_signature_request_views.xml',
        'views/wm_signature_portal_templates.xml',
        'views/sign_now_views.xml',
        'reports/wm_signature_report.xml',
        'reports/wm_signature_report_templates.xml',
        'views/wm_signature_menu_views.xml',
    ],
    'demo': [
        'demo/demo_waste_data.xml',
        'demo/demo_signature_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'wm_base/static/src/scss/primary_variables.scss',
        ],
        'web.assets_tests': [
            'wm_base/static/tests/tours/wm_dashboard_tour.js',
            'wm_base/static/tests/tours/wm_js_tour.js',
        ],
        'web.assets_frontend': [
            'wm_base/static/src/css/signature_portal.css',
            'wm_base/static/src/scss/loading_indicator.scss',
        ],
        'web.assets_backend': [
            'wm_base/static/src/scss/style.scss',
            'wm_base/static/src/scss/loading_indicator.scss',
            'wm_base/static/src/css/wm_premium.css',
            'wm_base/static/src/js/navbar.js',
            'wm_base/static/src/js/chatter_shadow_patch.js',
            'wm_base/static/src/xml/navbar.xml',
            'wm_base/static/src/css/wm_dashboard.css',
            'wm_base/static/src/components/wm_dashboard.xml',
            'wm_base/static/src/components/wm_dashboard.js',
            'wm_base/static/src/js/sign_now_dashboard.js',
            'wm_base/static/src/xml/sign_now_dashboard.xml',
            'wm_base/static/src/css/sign_now_dashboard.css',
        ],
        'web.assets_backend_lazy': [
            'wm_base/static/src/js/graph_renderer_patch.js',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'application': True,
}
