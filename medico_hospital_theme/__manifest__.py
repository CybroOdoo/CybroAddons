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
    'name': 'Medico Hospital Theme',
    'summary': 'Clean sidebar-based backend theme for Odoo',
    'description': """
Restyles the Odoo backend into a permanent left sidebar layout (app switcher,
grouped menu sections) with a soft neutral color palette, rounded cards and
pill-style badges, in the spirit of modern SaaS dashboards. A top bar toggle
switches the whole backend to a dark color scheme.
""",
    'category': 'Theme/Backend',
    'version': '20.0.1.0.0',
    'author': 'Cybrosys Techno Solutions',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'data': [
        'data/accent_color_asset.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'medico_hospital_theme/static/src/scss/primary_variables.scss',
            ),
            # Accent color chosen in Settings: an ir.attachment (not a file on
            # disk) rewritten by res.config.settings. Inserted between the
            # theme's variables and core's, so its plain assignments override
            # the theme defaults and feed core's derived colors ($o-action...).
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                '/_custom/medico_hospital_theme/accent_color.scss',
            ),
        ],
        'web.assets_backend': [
            'medico_hospital_theme/static/src/webclient/sidebar/sidebar.xml',
            'medico_hospital_theme/static/src/webclient/webclient_patch.xml',
            'medico_hospital_theme/static/src/webclient/control_panel_patch.xml',
            'medico_hospital_theme/static/src/webclient/sidebar/menu_icons.js',
            'medico_hospital_theme/static/src/webclient/color_scheme_toggle/color_scheme_toggle.xml',
            'medico_hospital_theme/static/src/webclient/color_scheme_toggle/color_scheme_toggle.js',
            'medico_hospital_theme/static/src/webclient/webclient_patch.js',
            'medico_hospital_theme/static/src/scss/backend_theme.scss',
            'medico_hospital_theme/static/src/webclient/sidebar/sidebar.scss',
            'medico_hospital_theme/static/src/views/control_panel.scss',
            'medico_hospital_theme/static/src/views/list_view.scss',
            'medico_hospital_theme/static/src/views/form_view.scss',
            'medico_hospital_theme/static/src/views/kanban_view.scss',
            'medico_hospital_theme/static/src/views/calendar_view.scss',
        ],
        # Dark color scheme (top bar toggle, see models/ir_http.py): the same
        # bundle recompiled with the dark palette loaded ahead of the theme's
        # own variables, plus the few dark-only rules.
        'web.assets_web_dark': [
            (
                'before',
                'medico_hospital_theme/static/src/scss/primary_variables.scss',
                'medico_hospital_theme/static/src/scss/primary_variables.dark.scss',
            ),
            'medico_hospital_theme/static/src/scss/backend_theme.dark.scss',
        ],
    },
    'images': ["static/description/banner.jpg","static/description/thumbnail.jpg"],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',

    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'auto_install': False,
}
