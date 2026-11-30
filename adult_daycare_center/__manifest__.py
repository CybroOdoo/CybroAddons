# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
##########################################################################
{
    'name': "Adult Day Care Center",
    'version': '18.0.1.0.0',
    'category': 'Services',
    'summary': 'Manage adult day care requests, members and activities',
    'description': 'A longer description of what this module does.',
    'author': "Cybrosys Techno Solutions",
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['crm', 'hr', 'project', 'sale_project', 'website'],
    'data': [
        'security/adult_daycare_center_groups.xml',
        'security/ir.model.access.csv',
        'data/website_data.xml',
        'views/res_partners_views.xml',
        'views/crm_lead_views.xml',
        'views/product_template_views.xml',
        'views/assessment_request_template.xml',
        'views/assessment_request_submit_template.xml',
        'views/activity_type_views.xml',
        'views/daycare_activities_views.xml',
        'views/sale_order_views.xml',
        'views/menu_views.xml',
        'reports/res_partner_report.xml',
        'reports/crm_lead_report.xml',
        'reports/sale_template_inherit.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'adult_daycare_center/static/src/js/assessment_form.js',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
