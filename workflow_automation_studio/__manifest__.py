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
    'name': 'Workflow Automation Studio',
    'version': '20.0.1.1.0',
    'category': 'Productivity',
    'summary': """Visual multi-step workflow builder for Odoo 20 Community:
    conditions, delays, loops, record search, error handling and run history on top of
    Automation Rules. Workflow automation, no-code automation, odoo20.""",
    'description': """
Workflow Automation Studio
==========================
Extends the standard Odoo Automation Rules (base_automation) with
multi-step workflows built in a visual, top-to-bottom builder:

* Every standard trigger: on create, on update, stage or state set,
  date-based, after creation or last update, incoming messages, webhooks,
  or only when called by another workflow.
* Action steps reusing every server action type (update or create a
  record, send a message, schedule an activity, add followers, send SMS,
  call a webhook, run Python code...).
* If / Else, Switch, Delay, Wait until a condition, Loop over related
  records, Call another workflow and Stop steps.
* Find records of any model and run steps for each one found.
* Try / Catch: undo a failing branch and follow another one instead.
* Export workflows to a file and import them in another database.
* Run history per record with a step-by-step log, retry, resume and cancel.
* Preview the path a record would take, or run a workflow on one record.
* Ready-to-use templates.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['base_automation', 'mail'],
    'data': [
        'security/workflow_automation_studio_security.xml',
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/workflow_studio_step_views.xml',
        'views/workflow_studio_run_views.xml',
        'views/base_automation_views.xml',
        'views/res_config_settings_views.xml',
        'wizard/workflow_studio_import_views.xml',
        'views/workflow_automation_studio_menus.xml',
        'data/workflow_template_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'workflow_automation_studio/static/src/**/*',
        ],
        'web.assets_tests': [
            'workflow_automation_studio/static/tests/tours/**/*',
        ],
    },
    'images': ['static/description/banner.gif'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
    'uninstall_hook': '_uninstall_hook',
}
