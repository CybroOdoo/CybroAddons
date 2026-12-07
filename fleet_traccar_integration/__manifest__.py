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
    'name': 'Fleet Traccar Integration',
    'version': '20.0.1.0.0',
    'category': 'Fleet',
    'summary': 'Real-time GPS vehicle tracking via Traccar integration',
    'description': '''Fleet Traccar Integration
=========================

Connect Odoo Fleet to a Traccar GPS server to track vehicle locations
and review trips, routes, and device events.

Configuration
-------------

* Set the Traccar server URL and credentials in Fleet Configuration.
* Import devices and link them to vehicles.
* Enable scheduled polling or configure token-authenticated webhooks.
''',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['fleet', 'mail'],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/traccar_config_views.xml',
        'views/fleet_vehicle_views.xml',
        'views/traccar_trip_views.xml',
        'views/traccar_event_views.xml',
        'views/tracking_dashboard_views.xml',
        'views/fleet_traccar_integration_menus.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
