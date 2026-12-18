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
#############################################################################

{
    'name': 'Medico AI',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'live_test_url': 'https://www.youtube.com/embed/oZj-6IlYyRQ?autoplay=1&mute=1&loop=1&playlist=oZj-6IlYyRQ&controls=1&rel=0&modestbranding=1',
    'summary': 'Ask questions about your hospital data in plain language, at a minimal AI cost',
    'description': """
Medico AI
=========

An AI assistant for Medico Hospital Management that answers questions on the
hospital's data, such as "today's appointments of Dr. Smith", "patients admitted
this week", "OPD invoices still unpaid" or "free beds per ward":
* Built on the hospital: its patients, appointments, OPD/IPD, wards, lab,
  pharmacy, billing and staff screens are understood as the data they show, and
  every hospital role can chat with it, within its own access rights
* A floating chat button on every screen opens the assistant in a small window

* An agent, not a pipeline: each message is first understood by Odoo's AI service
  (OLG) in one small call (what it asks, the request written as a whole, the
  data, names, count and chart it gives), then the right tool answers it: data,
  record creation, duplication, explanation, report, import or deep analysis
* The decision model (Jev) plans each query and decides, with its confidence, whether
  the data is enough, a short explanation is needed, or a deep analysis is worth it
* The data models a question is about are detected automatically from the menus
  and models the user can access: no model is hard coded
* The AI only writes a small query plan: records are read by Odoo itself, as the
  current user, so access rights, record rules and companies always apply
* Every question is decided anew, never answered from a cache, and the prompts are kept very small, to
  cost few tokens
* Questions that need an analysis are answered by Odoo's AI service (OLG)
* Questions can be asked by voice: the recording is turned into text by a speech to text model of
  OpenRouter, chosen in the settings, and its cost is shown apart
* Answers with data download as professional PDF reports, printed by the report engine of Odoo,
  with an executive summary written by Odoo's AI service
* A chat screen, a chat window in the systray, and settings for the OpenRouter key and model
    """,
    'depends': ['web', 'iap', 'mail', 'base_import', 'medico_hospital_management'],
    'data': [
        'security/medico_ai_security.xml',
        'security/ir.access.csv',
        'data/medico_ai_data.xml',
        'views/ai_chat_conversation_views.xml',
        'views/res_config_settings_views.xml',
        'views/medico_ai_menus.xml',
        'report/ai_chat_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'medico_ai/static/src/**/*.scss',
            'medico_ai/static/src/**/*.js',
            'medico_ai/static/src/**/*.xml',
        ],
    },
    'auto_install': False,
    'application': True,
    'installable': True,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
}
