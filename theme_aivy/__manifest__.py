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
    'name': 'Theme Aivy',
    'version': '20.0.1.0.0',
    'category': 'Theme/Creative',
    'summary': 'A warm, editorial website theme for creative and marketing '
               'agencies, with interactive snippets configurable from the '
               'website builder.',
    'description': 'Theme Aivy gives a creative or marketing agency a '
                   'complete website: home, pricing, process, portfolio, '
                   'services and contact pages, built from 23 snippets. '
                   'Interactive snippets such as the image marquee, the '
                   'pricing billing switch, animated stats, the filterable '
                   'portfolio, the services accordion and the stage '
                   'walkthrough are configured with their own builder '
                   'options.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'mass_mailing', 'website_mass_mailing'],
    'data': [
        'views/snippets/s_aivy_hero.xml',
        'views/snippets/s_aivy_pricing.xml',
        'views/snippets/s_aivy_process.xml',
        'views/snippets/s_aivy_accordion.xml',
        'views/snippets/s_aivy_page_head.xml',
        'views/snippets/s_aivy_walkthrough.xml',
        'views/snippets/s_aivy_work.xml',
        'views/snippets/s_aivy_service_index.xml',
        'views/snippets/s_aivy_contact.xml',
        'views/snippets/snippets.xml',
        'views/layout_templates.xml',
        'views/home_templates.xml',
        'views/pricing_templates.xml',
        'views/process_templates.xml',
        'views/portfolio_templates.xml',
        'views/services_templates.xml',
        'views/contact_templates.xml',
        'data/website_menu_data.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_aivy/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_aivy/static/src/scss/fonts.scss',
            'theme_aivy/static/src/scss/components.scss',
            'theme_aivy/static/src/scss/layout.scss',
            'theme_aivy/static/src/scss/snippets.scss',
            'theme_aivy/static/src/scss/inner_pages.scss',
            'theme_aivy/static/src/js/*.js',
            'theme_aivy/static/src/xml/aivy_templates.xml',
        ],
        'website.website_builder_assets': [
            'theme_aivy/static/src/js/builder/*.js',
            'theme_aivy/static/src/xml/builder/*.xml',
        ],
        'website.assets_inside_builder_iframe': [
            'theme_aivy/static/src/js/edit/*.edit.js',
            'theme_aivy/static/src/scss/edit_mode.edit.scss',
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
