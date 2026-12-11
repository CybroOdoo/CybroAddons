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
    'name': 'Theme OdoNova',
    'version': '20.0.1.0.0',
    'category': 'Theme/frontend',
    'summary': 'OdoNova website theme for ERP partners, IT consultancies and software agencies',
    'description': 'Theme OdoNova gives an ERP partner or IT consultancy a complete '
                   'website: home, industries, case studies, about and consultation '
                   'pages built from editable blocks, with a restyled header, footer '
                   'and login page.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'portal', 'auth_signup'],
    'data': [
        'views/snippets/s_odonova_hero.xml',
        'views/snippets/s_odonova_stats_clients.xml',
        'views/snippets/s_odonova_clients_ticker.xml',
        'views/snippets/s_odonova_services.xml',
        'views/snippets/s_odonova_modules.xml',
        'views/snippets/s_odonova_about_hero.xml',
        'views/snippets/s_odonova_about_mission.xml',
        'views/snippets/s_odonova_about_values.xml',
        'views/snippets/s_odonova_about_team.xml',
        'views/snippets/s_odonova_industries_hero.xml',
        'views/snippets/s_odonova_industries_featured.xml',
        'views/snippets/s_odonova_retail_ecommerce.xml',
        'views/snippets/s_odonova_industries_grid.xml',
        'views/snippets/s_odonova_cases_hero.xml',
        'views/snippets/s_odonova_cases_featured.xml',
        'views/snippets/s_odonova_cases_grid.xml',
        'views/snippets/s_odonova_consultation.xml',
        'views/snippets/s_odonova_cta.xml',
        'views/snippets/snippets.xml',
        'views/layout_templates.xml',
        'views/login_templates.xml',
        'views/home_templates.xml',
        'views/about_templates.xml',
        'views/industries_templates.xml',
        'views/case_studies_templates.xml',
        'views/contactus_templates.xml',
        'views/contactus_thank_you_templates.xml',
        'data/theme_website_menu_data.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_odonova/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_odonova/static/src/scss/layout.scss',
            'theme_odonova/static/src/scss/snippets.scss',
            'theme_odonova/static/src/scss/login.scss',
            'theme_odonova/static/src/js/stats.js',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
