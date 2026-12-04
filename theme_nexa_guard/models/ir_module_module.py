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
# pylint: disable=import-error

"""Theme removal cleanup for Nexa Guard website records."""

from odoo import models


class IrModuleModule(models.Model):  # pylint: disable=too-few-public-methods
    """Extend theme unloading to remove Nexa Guard pages and menus."""

    _inherit = "ir.module.module"

    def _theme_unload(self, website):
        """Remove Nexa Guard's regular website records when Studio unloads it.

        The standard theme cleanup deliberately skips website pages and menus.
        Nexa Guard defines these as regular records rather than theme templates,
        so remove only this theme's page keys and menu URLs after standard
        template cleanup has run.
        """
        super()._theme_unload(website)
        if not self.filtered(lambda module: module.name == "theme_nexa_guard"):
            return

        pages = self.env["website.page"].with_context(active_test=False).search(
            [
                ("key", "=like", "theme_nexa_guard.%"),
                "|",
                ("website_id", "=", website.id),
                ("website_id", "=", False),
            ]
        )
        pages.unlink()

        self.env["website.menu"].search(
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
