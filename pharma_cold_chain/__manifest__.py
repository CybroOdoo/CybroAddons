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
    'name': 'Pharmaceutical ERP - Cold Chain Management',
    'version': '19.0.1.0.0',
    'category': 'Manufacturing/Quality',
    'summary': 'Stage 3 Cold chain monitoring: temperature limits, logger readings, '
               'excursion detection, partial stock hold and QA disposition.',
    'description': 'Cold chain monitoring across storage and transit: enforces temperature limits, '
                   'verifies logger calibration, detects excursions, and manages Temperature Hold & QA disposition.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'pharmaceutical_base',
        'pharma_capa_deviation',
        'pharma_equipment_maintenance',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/pharma_cold_chain_security.xml',
        'data/pharma_cold_chain_data.xml',
        'data/ir_cron_data.xml',
        'views/stock_storage_category_views.xml',
        'views/product_template_views.xml',
        'views/maintenance_equipment_views.xml',
        'views/stock_location_views.xml',
        'views/stock_picking_views.xml',
        'views/stock_lot_views.xml',
        'views/res_config_settings_views.xml',
        'views/pharma_cold_monitoring_point_views.xml',
        'views/pharma_temperature_reading_views.xml',
        'views/pharma_cold_excursion_views.xml',
        'views/pharma_cold_hold_line_views.xml',
        'views/pharma_deviation_views.xml',
        'wizard/pharma_cold_reading_import_wizard_views.xml',
        'wizard/pharma_cold_reading_clash_wizard_views.xml',
        'wizard/pharma_cold_transit_warning_wizard_views.xml',
        'wizard/pharma_cold_hold_location_wizard_views.xml',
        'wizard/pharma_cold_destruction_wizard_views.xml',
        'report/pharma_cold_chain_reports.xml',
        'report/report_cold_chain_excursion.xml',
        'report/report_cold_chain_batch.xml',
        'report/report_cold_chain_shipment.xml',
        'views/menus.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
}

