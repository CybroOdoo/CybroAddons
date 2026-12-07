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
    'name': 'Employee Checklist',
    'version': '20.0.1.0.0',
    'category': 'Human Resources',
    'summary': """Manage Employee Entry & Exit Processes""",
    'description': """
Employee Checklist
==================
Track and manage employee entry and exit processes with checklist progress in Odoo 20.
This module extends the Employee Documents Expiry module (employee_documents_expiry)
to provide structured entry and exit checklists with automated progress tracking.

Key Features:
-------------
* Configure custom entry and exit checklists for employee onboarding and offboarding.
* Automatic completion tracking when matching employee documents are uploaded.
* Visual progress calculation for entry and exit completion percentages on employee profiles.
* Progress bar in the employee list view and optional progress widget in the Kanban view.
* Toggle Kanban progress bar display via HR General Settings.

Dependencies:
-------------
* hr: Core Odoo Human Resources module.
* employee_documents_expiry: Cybrosys module providing employee.checklist and hr.employee.document.
""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['hr', 'employee_documents_expiry'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/hr_employee_views.xml',
        'views/employee_checklist_views.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
