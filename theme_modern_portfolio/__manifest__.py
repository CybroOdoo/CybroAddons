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
    'name': 'Theme Modern Portfolio',
    'version': '20.0.1.0.0',
    'category': 'Theme/Website',
    'summary': 'Modern Portfolio Theme for Odoo Website',
    'description': 'A longer description of what this theme provides.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'images': [
        'static/description/banner.png',
        'static/description/theme_screenshot.jpg',
    ],
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/website_menu_data.xml',
        'views/portfolio_project_views.xml',
        'views/website_templates.xml',
        'views/homepage.xml',
        'views/website_project_detail.xml',
        'views/website_contactus.xml',
        'views/snippets/snippet_groups.xml',
        'views/snippets/snippets_templates.xml',
        'views/snippets/portfolio_hero_templates.xml',
        'views/snippets/portfolio_welcome_templates.xml',
        'views/snippets/portfolio_stats_templates.xml',
        'views/snippets/portfolio_grid_templates.xml',
        'views/snippets/portfolio_about_templates.xml',
        'views/snippets/portfolio_features_templates.xml',
        'views/snippets/portfolio_contact_templates.xml',
        'views/snippets/portfolio_featured_project_template.xml',
        'views/snippets/portfolio_technologies_template.xml',
        'views/snippets/project/project_layout.xml',
        'views/snippets/project/project_feature.xml',
        'views/snippets/project/project_three_column.xml',
        'views/snippets/project/project_two_column.xml',
        'views/snippets/project/project_steps.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            '/theme_modern_portfolio/static/src/fonts/fonts.css',
            '/theme_modern_portfolio/static/src/css/style.css',
            '/theme_modern_portfolio/static/src/js/*.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
