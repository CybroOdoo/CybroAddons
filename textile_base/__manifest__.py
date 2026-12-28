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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Textile Base',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Central hub for Textile ERP settings, master data, purchasing, sales, and equipment maintenance.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'account',
        'hr',
        'mail',
        'maintenance',
        'mrp',
        'product',
        'purchase',
        'purchase_stock',
        'sale',
        'sale_stock',
        'sales_team',
        'stock',
        'uom',
        'web',
    ],
    'data': [
        'security/textile_security.xml',
        'security/ir.access.csv',
        'data/product_category_data.xml',
        'data/equipment_cron.xml',
        'views/res_partner_views.xml',
        'views/product_template_views.xml',
        'views/purchase_order_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/fabric_type_views.xml',
        'views/mrp_workcenter_views.xml',
        'views/res_config_settings_views.xml',
        'views/equipment_views.xml',
        'views/maintenance_request_views.xml',
        'wizard/recurring_frequency_wizard_views.xml',
        'views/textile_menus.xml',
        'views/equipment_menus.xml',
        'views/login_templates.xml',
        'data/textile_data.xml',
    ],
    'demo': [
        'data/textile_purchase_demo.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'textile_base/static/src/scss/primary_variables.scss',
            ),
        ],
        'web.assets_backend': [
            'textile_base/static/src/scss/theme.scss',
            'textile_base/static/src/theme_colors.js',
            'textile_base/static/src/dropdown/dropdown_hover.js',
            'textile_base/static/src/app_rail/app_rail.scss',
            'textile_base/static/src/app_rail/app_rail.js',
            'textile_base/static/src/app_rail/app_rail.xml',
            'textile_base/static/src/app_grid/app_grid.scss',
            'textile_base/static/src/app_grid/app_grid.js',
            'textile_base/static/src/app_grid/app_grid.xml',
            'textile_base/static/src/chatter/bottom_chatter.js',
            'textile_base/static/src/fields/field_overrides.xml',
        ],
        'web.assets_frontend': [
            'textile_base/static/src/scss/login.scss',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'application': True,
}
