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
"""Shared helpers for theme_levelup tests."""
import re

from odoo.tools.misc import file_path

MODULE = "theme_levelup"

# Every QWeb template shipped by the module, keyed by XML id.
PAGE_TEMPLATES = {
    "theme_levelup.about_page": "/about",
    "theme_levelup.portfolio_page": "/portfolio",
    "theme_levelup.team_page": "/team",
    "theme_levelup.service_page": "/service",
}

SNIPPET_TEMPLATES = [
    "theme_levelup.awards",
    "theme_levelup.service",
    "theme_levelup.latest_features",
    "theme_levelup.excited",
    "theme_levelup.client",
    "theme_levelup.client_testimonial",
    "theme_levelup.banner",
    "theme_levelup.index_about",
    "theme_levelup.gallery",
    "theme_levelup.latest_blog",
]

INHERITED_VIEWS = {
    "theme_levelup.theme_levelup_header": "website.layout",
    "theme_levelup.xtream_custom_layout": "website.layout",
    "theme_levelup.theme_mars_footer": "website.footer_custom",
    "theme_levelup.levelup_shop": "website.contactus",
    "theme_levelup.theme_levelup_blog": "website_blog.blog_post_short",
    "theme_levelup.levelup_blog_post_loop": "website_blog.posts_loop",
    "theme_levelup.theme_levelup_banner_snippet": "website.snippets",
}

IMG_SRC_RE = re.compile(r'<img[^>]*?\ssrc="([^"]+)"', re.S)


def activate_theme(env):
    """Make theme_levelup the active theme of the default website.

    Odoo only applies views of a theme_* module on websites whose
    theme_id is that module. Installing with -i does not set it, so
    without this the header/footer are not replaced and the
    /about, /team... templates are 'not found' (404).
    """
    Website = env["website"]
    # Don't rely on the 'website.default_website' xmlid: it may not exist.
    website = env.ref("website.default_website", raise_if_not_found=False)
    if not website:
        website = Website.search([], order="sequence, id", limit=1)
    if not website:
        website = Website.create({"name": "LevelUp Test Website"})

    theme = env["ir.module.module"].search([("name", "=", MODULE)], limit=1)
    website.theme_id = theme
    # Setting theme_id alone does not copy the theme's views/pages/menus to
    # the website: that is what _theme_load does (it creates the
    # website-specific copies of theme.ir.ui.view etc.). Without it every
    # theme template is "not found (website: 1)" and pages return 404.
    theme._theme_load(website)
    env.flush_all()
    # Odoo 20: clear the QWeb templates cache via the transaction.
    env.transaction.invalidate_ormcache("templates")
    return website


def module_file_exists(url_path):
    """Return True if '/theme_levelup/static/...' maps to a real file."""
    try:
        file_path(url_path.lstrip("/"))
        return True
    except (FileNotFoundError, ValueError):
        return False
