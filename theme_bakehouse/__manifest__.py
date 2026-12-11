# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
# pylint: disable=missing-module-docstring,manifest-required-author

{
    'name': 'Bake House Theme',
    'version': '19.0.1.0.0',
    'category': 'Theme/Creative',
    'summary': 'Artisan bakery theme with a sidebar navigation and a warm, editorial feel',
    'description': """
Bake House Theme
================
An editorial Odoo 19 website theme crafted for artisan bakeries, cafes, and patisseries.

Key Features
------------
* Collapsible left-rail sidebar navigation with warm cream, brown, and brass accents.
* Custom homepage, menu catalog with category filtering, specialties, story, contact, and custom order pages.
* Reusable Odoo Website Builder snippets for hero banners, marquee ribbons, featured product grids, timelines, FAQs, testimonials, and galleries.
* Three-step custom bakery order enquiry form creating Bake House order records linked to CRM leads.
* Styled Odoo eCommerce shop, cart, and checkout templates.
""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'website',
        'website_crm',
        'website_sale',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/order_sequence.xml',
        'data/generate_primary_template.xml',
        'data/images.xml',
        'views/order_views.xml',
        'views/snippets/s_bakehouse_hero.xml',
        'views/snippets/s_bakehouse_marquee.xml',
        'views/snippets/s_bakehouse_product_grid.xml',
        'views/snippets/s_bakehouse_about.xml',
        'views/snippets/s_bakehouse_banner.xml',
        'views/snippets/s_bakehouse_features.xml',
        'views/snippets/s_bakehouse_cta.xml',
        'views/snippets/s_bakehouse_page_hero.xml',
        'views/snippets/s_bakehouse_bake_times.xml',
        'views/snippets/s_bakehouse_menu_filter.xml',
        'views/snippets/s_bakehouse_story_intro.xml',
        'views/snippets/s_bakehouse_process.xml',
        'views/snippets/s_bakehouse_timeline.xml',
        'views/snippets/s_bakehouse_counters.xml',
        'views/snippets/s_bakehouse_specialties_list.xml',
        'views/snippets/s_bakehouse_testimonials.xml',
        'views/snippets/s_bakehouse_order_wizard.xml',
        'views/snippets/s_bakehouse_contact_hero.xml',
        'views/snippets/s_bakehouse_visit.xml',
        'views/snippets/s_bakehouse_faq.xml',
        'views/snippets/s_bakehouse_gallery.xml',
        'views/snippets/snippets.xml',
        'views/pages/home.xml',
        'views/pages/menu.xml',
        'views/pages/specialties.xml',
        'views/pages/story.xml',
        'views/pages/contact.xml',
        'views/pages/order.xml',
        'views/header.xml',
        'views/footer.xml',
        'views/checkout_templates.xml',
        'data/pages.xml',
        'data/menus.xml',
    ],
    'demo': [
        'data/demo_products.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_bakehouse/static/src/scss/primary_variables.scss',
        ],
        'web._assets_frontend_helpers': [
            'theme_bakehouse/static/src/scss/bootstrap_overridden.scss',
        ],
        'web.assets_frontend': [
            'theme_bakehouse/static/src/css/design.css',
            'theme_bakehouse/static/src/css/rail_and_footer.css',
            'theme_bakehouse/static/src/scss/theme.scss',
            'theme_bakehouse/static/src/scss/checkout.scss',
            'theme_bakehouse/static/src/js/menu_filter.js',
            'theme_bakehouse/static/src/js/order_wizard.js',
            'theme_bakehouse/static/src/js/theme.js',
        ],
    },
    'configurator_snippets': {
        'homepage': [
            's_bakehouse_hero',
            's_bakehouse_marquee',
            's_bakehouse_product_grid',
            's_bakehouse_about',
            's_bakehouse_banner',
            's_bakehouse_features',
            's_bakehouse_cta',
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
