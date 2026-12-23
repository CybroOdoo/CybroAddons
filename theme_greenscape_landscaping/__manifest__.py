# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
{
    'name': 'Theme Greenscape Landscaping',
    'version': '20.0.1.0.0',
    'category': 'Theme/Environment',
    'summary': 'Landscaping and garden services theme with a project portfolio, '
               'quote form and ready-made snippets.',
    'description': """
Theme Greenscape Landscaping gives landscaping, garden design and lawn care
businesses a complete Odoo Website. It adds a homepage, services, projects,
about and contact pages, a project portfolio managed from the backend, and
reusable snippets for the hero, trust indicators, services, testimonials and
work process sections.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'website_crm'],
    'data': [
        'security/ir.access.csv',
        'views/service_templates.xml',
        'views/project_templates.xml',
        'data/website_page_data.xml',
        'views/layout_templates.xml',
        'views/home_templates.xml',
        'views/contact_templates.xml',
        'views/about_templates.xml',
        'views/greenscape_project_views.xml',
        'views/snippets/s_hero.xml',
        'views/snippets/s_trust.xml',
        'views/snippets/s_about.xml',
        'views/snippets/s_services.xml',
        'views/snippets/s_testimonials.xml',
        'views/snippets/s_process.xml',
        'views/snippets/s_cta.xml',
        'views/snippets/snippets.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_greenscape_landscaping/static/src/scss/style.scss',
            'theme_greenscape_landscaping/static/src/js/main.js',
        ],
    },
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
