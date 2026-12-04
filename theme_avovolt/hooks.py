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
"""Cleanup hooks for the Avovolt theme."""

AVOVOLT_MENU_NAMES = ["About Us", "Technology", "Membership", "Locations"]
AVOVOLT_MENU_URLS = ["/about-us", "/technology", "/membership", "/locations"]


def cleanup_avovolt_website_records(env, website=None):
    """Remove Avovolt's published pages and navigation menus."""
    page_domain = [("key", "=like", "theme_avovolt.%")]
    if website:
        page_domain += ["|", ("website_id", "=", website.id), ("website_id", "=", False)]
    env["website.page"].with_context(active_test=False).search(page_domain).unlink()
    env["website.menu"].search(
        [
            ("name", "in", AVOVOLT_MENU_NAMES),
            ("url", "in", AVOVOLT_MENU_URLS),
        ]
    ).unlink()


def uninstall_hook(env):
    """Delete Avovolt-owned pages and menus on module uninstall."""
    cleanup_avovolt_website_records(env)
