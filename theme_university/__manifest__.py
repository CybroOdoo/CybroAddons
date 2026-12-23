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
    'name': 'Theme University',
    'version': '17.0.1.0.0',
    'category': 'Theme/Education',
    'summary': 'Premium University Website Theme',
    'description': 'A longer description of what this theme provides.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['mail', 'website', 'website_event', 'website_mass_mailing'],
    'data': [
        'security/ir.model.access.csv',
        'data/mailing_list_data.xml',
        'data/university_data.xml',
        'data/website_menu_data.xml',
        'views/university_admission_views.xml',
        'views/university_application_views.xml',
        'views/university_program_views.xml',
        'views/application_form_templates.xml',
        'views/snippets/s_hero_banner.xml',
        'views/snippets/s_ticker.xml',
        'views/snippets/s_programs_section.xml',
        'views/snippets/s_why_choose_us.xml',
        'views/snippets/s_stats_section.xml',
        'views/snippets/s_events_section.xml',
        'views/snippets/s_testimonials.xml',
        'views/snippets/s_research_section.xml',
        'views/snippets/s_gallery_section.xml',
        'views/snippets/s_cta_section.xml',
        'views/snippets/s_news_section.xml',
        'views/snippets/s_logos_bar.xml',
        'views/snippets/s_page_sections.xml',
        'views/snippets/s_common_snippets.xml',
        'views/layout_templates.xml',
        'views/home_templates.xml',
        'views/about_templates.xml',
        'views/academics_templates.xml',
        'views/campus_life_templates.xml',
        'views/research_templates.xml',
        'views/contact_templates.xml',
        'views/undergraduate_templates.xml',
        'views/graduate_templates.xml',
        'views/online_learning_templates.xml',
        'views/research_centers_templates.xml',
        'views/housing_dining_templates.xml',
        'views/clubs_orgs_templates.xml',
        'views/athletics_templates.xml',
        'views/health_wellness_templates.xml',
        'views/events_page_templates.xml',
        'views/apply_templates.xml',
    ],
    'demo': [
        'demo/university_program_data.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_university/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_university/static/src/scss/style.scss',
            'theme_university/static/src/js/theme.js',
        ],
    },
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
