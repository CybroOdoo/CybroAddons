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
    'name': 'Velox Sports Theme',
    'version': '20.0.1.0.0',
    'category': 'Theme/eCommerce',
    'summary': 'Advanced Sports eCommerce Theme',
    # Velox is maintained by Cybrosys and is outside the OCA.
    # pylint: disable-next=manifest-required-author
    'description': 'A longer description of what this theme provides.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['website_sale', 'website_mass_mailing'],
    'data': [
        'data/product_attribute_data.xml',
        'data/mailing_list_data.xml',
        'views/header.xml',
        'views/footer.xml',
        'views/snippets/velox_product_card.xml',
        'views/snippets/s_velox_hero.xml',
        'views/snippets/s_velox_features.xml',
        'views/snippets/s_velox_new_arrivals.xml',
        'views/snippets/s_velox_sale_products.xml',
        'views/snippets/s_velox_sport_categories.xml',
        'views/snippets/s_velox_club_banner.xml',
        'views/snippets/s_velox_trending_grid.xml',
        'views/snippets/s_velox_seasonal_banner.xml',
        'views/snippets/s_velox_testimonials.xml',
        'views/snippets/s_velox_stats.xml',
        'views/snippets/s_velox_featured_product.xml',
        'views/snippets/snippet_groups.xml',
        'views/pages.xml',
        'views/shop_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            ('prepend', 'theme_velox/static/src/scss/variables.scss'),
            'theme_velox/static/src/scss/theme.scss',
            'theme_velox/static/src/scss/snippets.scss',
            'theme_velox/static/src/scss/shop.scss',
            'theme_velox/static/src/scss/mobile.scss',
            'theme_velox/static/src/js/theme.js',
        ],
    },
    'images': [
        'static/description/theme_screenshot.jpg',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
