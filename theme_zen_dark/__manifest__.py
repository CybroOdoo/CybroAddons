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
    'name': 'Theme Zen Dark',
    'version': '20.0.1.0.0',
    'category': 'Theme/Corporate',
    'summary': 'Dark corporate theme with editable website blocks, a blog, and a shop',
    'description': (
        'Build a corporate website with a dark visual style, editable blocks, '
        'and About, Services, Portfolio, and Contact layouts. Includes a blog '
        'with recent posts and filters, plus a shop with product pagination.'
    ),
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['portal', 'website', 'website_blog', 'website_sale'],
    'data': [
        'views/index/index_banner.xml',
        'views/index/index_about.xml',
        'views/index/index_testimonial.xml',
        'views/index/index_blog.xml',
        'views/index/index_partners.xml',
        'views/index/index_recent.xml',
        'views/index/index_video.xml',
        'views/about/about.xml',
        'views/service/service.xml',
        'views/portfolio/portfolio.xml',
        'views/recent_post.xml',
        'views/contact.xml',
        'views/blog.xml',
        'views/shop.xml',
        'views/blog_inherit.xml',
        'views/blog_details.xml',
        'views/website_templates.xml',
        'views/snippets/snippets.xml'
    ],
    'assets': {
        'web.assets_frontend': [
            'theme_zen_dark/static/src/css/animate.min.css',
            'theme_zen_dark/static/src/css/style.css',
            'theme_zen_dark/static/src/css/style2.css',
            'theme_zen_dark/static/src/css/video.css',
            'theme_zen_dark/static/src/css/compatibility.css',
            'theme_zen_dark/static/src/js/custom_nav.js',
            'theme_zen_dark/static/src/js/video.js',
        ]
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
