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
"""Cleanup hooks for the Nexa Guard theme."""


def uninstall_hook(env):
    """Remove Nexa Guard website pages and menus on module uninstall too."""
    pages = env["website.page"].with_context(active_test=False).search(
        [("key", "=like", "theme_nexa_guard.%")]
    )
    pages.unlink()
    env["website.menu"].search(
        [
            (
                "name",
                "in",
                ["About Us", "Technology", "Services", "FAQ", "Contact Us"],
            ),
            (
                "url",
                "in",
                ["/about-us", "/technology", "/services", "/faq", "/contactus"],
            ),
        ]
    ).unlink()
