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
# The checklist sets the Cybrosys author and the description key; the two OCA
# rules of pylint-odoo about them do not apply.
# pylint: disable=manifest-required-author,manifest-deprecated-key
{
    'name': 'Theme TidyNest',
    'version': '20.0.1.0.0',
    'category': 'Theme/Website',
    'summary': 'A refined website theme for a home cleaning service, with an '
               'online booking flow.',
    'description': 'Theme TidyNest gives a home cleaning company a complete '
                   'website: a burgundy and ivory design with a floating '
                   'header, a hero slider, a pinned horizontal services '
                   'gallery, stacking steps, a before and after slider, '
                   'reviews taken from records, a rounded footer and smooth '
                   'scrolling with scroll animations. Customers sign in with '
                   'the standard portal, book a cleaning in five steps '
                   '(service, home, date and time, address, review) and follow '
                   'their bookings in My Bookings. Every booking is a lead of '
                   'the CRM with its price computed on the server.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website', 'crm', 'website_crm', 'website_mass_mailing',
                'portal', 'auth_signup'],
    'data': [
        'security/ir.access.csv',
        'data/tidynest_data.xml',
        'views/tidynest_service_views.xml',
        'views/tidynest_testimonial_views.xml',
        'views/crm_lead_views.xml',
        'views/res_config_settings_views.xml',
        'views/snippets/s_tidynest_addons.xml',
        'views/snippets/s_tidynest_before_after.xml',
        'views/snippets/s_tidynest_bento.xml',
        'views/snippets/s_tidynest_compare.xml',
        'views/snippets/s_tidynest_contact.xml',
        'views/snippets/s_tidynest_day.xml',
        'views/snippets/s_tidynest_difference.xml',
        'views/snippets/s_tidynest_eco.xml',
        'views/snippets/s_tidynest_faq.xml',
        'views/snippets/s_tidynest_final_cta.xml',
        'views/snippets/s_tidynest_hero.xml',
        'views/snippets/s_tidynest_offer.xml',
        'views/snippets/s_tidynest_page_hero.xml',
        'views/snippets/s_tidynest_pillars.xml',
        'views/snippets/s_tidynest_prep.xml',
        'views/snippets/s_tidynest_process.xml',
        'views/snippets/s_tidynest_promise.xml',
        'views/snippets/s_tidynest_reviews.xml',
        'views/snippets/s_tidynest_service_row.xml',
        'views/snippets/s_tidynest_services_gallery.xml',
        'views/snippets/s_tidynest_stats.xml',
        'views/snippets/s_tidynest_steps.xml',
        'views/snippets/s_tidynest_steps_stack.xml',
        'views/snippets/snippets.xml',
        'views/layout_templates.xml',
        'views/header_templates.xml',
        'views/booking_templates.xml',
        'views/home_templates.xml',
        'views/page_templates.xml',
        'views/contact_templates.xml',
        'data/website_menu_data.xml',
    ],
    'demo': [
        'demo/tidynest_testimonial_demo.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'theme_tidynest/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'theme_tidynest/static/lib/lenis/lenis.min.js',
            'theme_tidynest/static/src/scss/fonts.scss',
            'theme_tidynest/static/src/scss/icons.scss',
            'theme_tidynest/static/src/scss/tidynest.scss',
            'theme_tidynest/static/src/scss/home.scss',
            'theme_tidynest/static/src/scss/pages.scss',
            'theme_tidynest/static/src/scss/booking.scss',
            'theme_tidynest/static/src/scss/header.scss',
            'theme_tidynest/static/src/scss/footer.scss',
            'theme_tidynest/static/src/scss/odoo_overrides.scss',
            'theme_tidynest/static/src/js/tidynest_motion.js',
            'theme_tidynest/static/src/js/tidynest_snippets.js',
            'theme_tidynest/static/src/js/tidynest_booking.js',
        ],
        'website.assets_inside_builder_iframe': [
            'theme_tidynest/static/src/scss/edit_mode.edit.scss',
        ],
        'html_builder.iframe_add_dialog': [
            'theme_tidynest/static/src/scss/edit_mode.edit.scss',
        ],
    },
    'license': 'LGPL-3',
    'images': [
        'static/description/banner.jpg',
        'static/description/theme_screenshot.jpg',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}
