# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
    'name': 'Odoo20 Budget Management',
    'version': '20.0.2.0.0',
    'category': 'Accounting',
    'summary': """Budgets for Odoo 20 Community: plan per budgetary position and
    analytic account, compare with the posted actuals.""",
    'description': """Budgetary positions group accounts as expense or
    revenue. A budget gives each position (and, optionally, analytic account)
    a planned amount over a period, spread evenly or due at a date; the lines
    show the posted actuals, the amount planned to date, the variance, the
    share used and an over-budget warning.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['base', 'account', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/budget_cron.xml',
        'views/account_analytic_account_views.xml',
        'wizard/budget_wizard_views.xml',
        'views/account_budget_views.xml',
        'views/account_move_views.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
