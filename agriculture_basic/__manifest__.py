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
    'name': 'Agriculture Base',
    'version': '20.0.1.0.0',
    'category': 'Agriculture',
    'summary': 'Farms, plots, crop cycles, field activities, machinery, harvests, livestock, analytic costs and reports',
    'description': '\nInstall this module to start with the basics a small farm needs:\nfarms, blocks and plots, crops and crop cycles with costs, field activities, harvest records,\nthe Farm Overview, Inventory and Finance dashboards, and crop reports.\n\nEverything else (livestock and poultry, processing, storage, quality, sales, \ncompliance) is switched on when needed from\nAgriculture > Configuration > Settings. Ticking a feature installs it and anything it depends on.\n',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'mail',
        'product',
        'stock',
        'stock_account',
        'analytic',
        'account',
        'purchase_stock',
        'sale_stock',
        'hr_timesheet',
        'maintenance',
    ],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'data/analytic_plan_data.xml',
        'data/sequence_data.xml',
        'data/soil_type_data.xml',
        'data/data.xml',
        'data/activity_data.xml',
        'data/equipment_data.xml',
        'views/crop_views.xml',
        'views/farm_plot_views.xml',
        'views/crop_cycle_views.xml',
        'views/harvest_views.xml',
        'views/livestock_views.xml',
        'views/livestock_trade_views.xml',
        'views/animal_purchase_views.xml',
        'views/product_views.xml',
        'views/cost_line_views.xml',
        'views/menus.xml',
        'views/field_activity_views.xml',
        'views/irrigation_views.xml',
        'views/scouting_views.xml',
        'views/seed_views.xml',
        'views/labour_views.xml',
        'views/weather_log_views.xml',
        'views/equipment_views.xml',
        'views/harvest_sale_views.xml',
        'report/cost_statement.xml',
        'views/crop_budget_views.xml',
        'views/account_move_views.xml',
        'views/dashboard_views.xml',
        'views/harvest_report_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/demo_records.xml',
        'demo/livestock_demo.xml',
        'demo/crop_demo.xml',
        'demo/livestock_master_demo.xml',
        'demo/livestock_records_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'agriculture_basic/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,

    'auto_install': False,
}
