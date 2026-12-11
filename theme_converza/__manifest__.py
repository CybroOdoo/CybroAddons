# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys (<https://www.cybrosys.com>)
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
    'name': 'Theme Converza',
    'version': '20.0.1.0.0',
    'category': 'Theme/frontend',
    'summary': 'Digital Marketing & Growth Agency Website Theme',
    'description': 'Theme Converza is a modern Odoo 20 website theme for digital '
                   'marketing and growth agencies, featuring dedicated pages for '
                   'Services, Results, Case Studies, Pricing, Blog, and About Us.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['website_blog',
                'website',
                'website_mass_mailing'],
    'data': [
        'views/header_templates.xml',
        'views/footer_templates.xml',
        'views/home_page.xml',
        'views/service_page.xml',
        'views/case_study_page.xml',
        'views/result_page.xml',
        'views/pricing_page.xml',
        'views/blog_page.xml',
        'views/about_us_page.xml',
        'views/contact_us.xml',
        'data/menu_data.xml',

        'views/snippets/snippets.xml',
        'views/snippets/s_service_templates.xml',
        'views/snippets/s_marketing_snippets.xml',
        'views/snippets/s_about_template.xml',
        'views/snippets/s_result_analytics.xml',
        'views/snippets/s_process_template.xml',
        'views/snippets/s_pricing_template.xml',
        'views/snippets/s_testimonials_template.xml',
        'views/snippets/s_case_study_template.xml',
        'views/snippets/s_team_template.xml',
        'views/snippets/s_insights_template.xml',
        'views/snippets/s_contact_template.xml',


    ],
    'assets': {
        'web.assets_frontend': [
            "theme_converza/static/src/css/style.css",
            "/web/static/lib/Chart/Chart.js",
            "theme_converza/static/src/js/main.js",
        ],
    },
    'images': ['static/description/banner.png', 'static/description/theme_screenshot.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
