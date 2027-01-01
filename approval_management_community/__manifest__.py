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
    'name': 'Approval Management',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': """odoo20 approval, approval management, multi level approval, dynamic approval, approval request, sales, purchase and invoice approval for Community""",
    'description': """
Approval Management
===================
Puts any Odoo button, or any request people fill in, through approval levels that are set up on one simple form.

* Approval Flows - pick a document type and one of its buttons, or create a request type
* Approval Levels - users, a group or a user on the document, asked one level after the other
* Approvals - a status panel on the document, a To Approve list and a to-do for each approver
* Requests - people fill in the fields of a request type, submit it and follow it
* Automatic Run - the held action runs after the last approval, with the requester's own rights
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['mail', 'rpc'],
    'data': [
        'security/approval_management_community_groups.xml',
        'security/ir.access.csv',
        'data/approval_management_data.xml',
        'data/mail_activity_type_data.xml',
        'views/approval_management_flow_views.xml',
        'views/approval_management_request_views.xml',
        'wizard/approval_management_decision_views.xml',
        'views/approval_management_menus.xml',
    ],
    'demo': [
        'data/approval_management_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'approval_management_community/static/src/approval_button_picker/approval_button_picker.js',
            'approval_management_community/static/src/approval_button_picker/approval_button_picker.xml',
            'approval_management_community/static/src/approval_status_panel/approval_status_service.js',
            'approval_management_community/static/src/approval_status_panel/approval_status_panel.js',
            'approval_management_community/static/src/approval_status_panel/approval_status_panel.xml',
            'approval_management_community/static/src/approval_status_panel/form_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'post_load': '_post_load',
    'uninstall_hook': '_uninstall_hook',
    'installable': True,
    'auto_install': False,
    'application': True,
}
