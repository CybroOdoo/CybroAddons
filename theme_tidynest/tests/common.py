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


def apply_theme(env):
    """Apply Theme TidyNest to the website the tests browse.

    Installing the module does not apply the theme to a website, and without
    it the theme pages and templates answer with a 404. The theme is loaded
    inside the test transaction, so the database is left as it was.

    :param env: the environment of the test class.
    :return: the website.
    """
    website = env['website'].search([], limit=1)
    theme = env.ref('base.module_theme_tidynest')
    if website.theme_id != theme:
        theme._theme_remove(website)
        website.theme_id = theme
        theme._theme_load(website)
        env['theme.utils'].with_context(website_id=website.id)._post_copy(theme)
    return website
